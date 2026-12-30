#!/usr/bin/python

# Copyright (c) 2026 Automatio
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: web_page
short_description: Read a web page as Markdown
version_added: 1.0.0
description:
  - Reads a page and returns its main content as Markdown.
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
attributes:
  check_mode:
    support: full
    description: Changes nothing, so it runs in check mode too, and is charged there too.
  diff_mode:
    support: none
    description: Returns the changes a module makes.
"""

EXAMPLES = r"""
- name: Read the page after a deployment
  automatio.agent.web_page:
    url: https://www.example.com/pricing
  delegate_to: localhost
  run_once: true
  register: page

- name: Stop when the new price is not on the page
  ansible.builtin.assert:
    that: "'$18' in page.content"
"""

RETURN = r"""
url:
  description: Address that was read.
  returned: success
  type: str
  sample: https://example.com
title:
  description: Title of the page.
  returned: success
  type: str
  sample: Example Domain
content:
  description: Main content of the page, as Markdown.
  returned: success
  type: str
  sample: "# Example Domain"
truncated:
  description: Whether RV(content) was cut, which happens over about 1.4 million characters.
  returned: success
  type: bool
  sample: false
credits_charged:
  description: Credits this call cost.
  returned: success
  type: float
  sample: 1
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
            **auth_argument_spec()
        ),
        supports_check_mode=True,
    )
    params = module.params
    try:
        data, credits = AutomatioClient(params).tool(
            "web_read_url",
            dict(
                url=params["url"],
            ),
        )
    except AutomatioError as error:
        module.fail_json(msg=str(error), http_status=error.status)
    module.exit_json(
        changed=False,
        url=data.get("url"),
        title=data.get("title"),
        content=data.get("content"),
        truncated=bool(data.get("truncated")),
        credits_charged=credits,
    )


if __name__ == "__main__":
    main()
