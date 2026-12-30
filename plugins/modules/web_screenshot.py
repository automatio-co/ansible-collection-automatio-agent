#!/usr/bin/python

# Copyright (c) 2026 Automatio
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: web_screenshot
short_description: Take a screenshot of a web page
version_added: 1.0.0
description:
  - Opens a page in a real browser and returns the address of the picture. M(ansible.builtin.get_url) saves it.
author:
  - Automatio (@automatio-co)
extends_documentation_fragment:
  - automatio.agent.auth
options:
  url:
    description:
      - The address of the page.
    type: str
    required: true
  device:
    description:
      - The screen to show the page on. V(desktop) is 1920 x 1080, V(tablet) 820 x 1180, V(mobile) 390 x 844.
    type: str
    choices: [desktop, tablet, mobile]
    default: desktop
  full_page:
    description:
      - Whether to take the whole page, not only the part a visitor sees first.
    type: bool
    default: false
  wait_for_selector:
    description:
      - A CSS selector to wait for before the picture is taken.
    type: str
attributes:
  check_mode:
    support: full
    description: Changes nothing, so it runs in check mode too, and is charged there too.
  diff_mode:
    support: none
    description: Returns the changes a module makes.
"""

EXAMPLES = r"""
- name: Take a picture of the page after a deployment
  automatio.agent.web_screenshot:
    url: https://www.example.com
    device: mobile
  delegate_to: localhost
  run_once: true
  register: shot

- name: Keep the picture
  ansible.builtin.get_url:
    url: "{{ shot.screenshot_url }}"
    dest: ./after-deploy.png
    mode: "0644"
  delegate_to: localhost
  run_once: true
"""

RETURN = r"""
screenshot_url:
  description: Address of the picture.
  returned: success
  type: str
  sample: https://example.com/shot.png
expires_at:
  description: When that address stops working.
  returned: when the API names a time
  type: str
  sample: "2026-12-31T12:00:00Z"
title:
  description: Title of the page.
  returned: success
  type: str
  sample: Example Domain
credits_charged:
  description: Credits this call cost.
  returned: success
  type: float
  sample: 2
"""

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.automatio.agent.plugins.module_utils.api import (
    AutomatioClient,
    AutomatioError,
    auth_argument_spec,
)


def main():
    module = AnsibleModule(
        argument_spec=dict(
            url=dict(type="str", required=True),
            device=dict(type="str", choices=["desktop", "tablet", "mobile"], default="desktop"),
            full_page=dict(type="bool", default=False),
            wait_for_selector=dict(type="str"),
            **auth_argument_spec()
        ),
        supports_check_mode=True,
    )
    params = module.params
    try:
        data, credits = AutomatioClient(params).tool(
            "web_screenshot",
            dict(
                url=params["url"],
                device=params["device"],
                fullPage=params["full_page"],
                waitForSelector=params["wait_for_selector"],
            ),
        )
    except AutomatioError as error:
        module.fail_json(msg=str(error), http_status=error.status)
    module.exit_json(
        changed=False,
        screenshot_url=data.get("screenshotUrl"),
        expires_at=data.get("expiresAt"),
        title=data.get("title"),
        credits_charged=credits,
    )


if __name__ == "__main__":
    main()
