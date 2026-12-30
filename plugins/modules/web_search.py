#!/usr/bin/python

# Copyright (c) 2026 Automatio
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: web_search
short_description: Search the web
version_added: 1.0.0
description:
  - Searches the web and returns titles, addresses and short previews. M(automatio.agent.web_page) reads a page.
author:
  - Automatio (@automatio-co)
extends_documentation_fragment:
  - automatio.agent.auth
options:
  query:
    description:
      - What to search for.
    type: str
    required: true
  country:
    description:
      - Two-letter country code, for results of one country. Leave it out for a general search.
    type: str
  language:
    description:
      - Two-letter language code for the results.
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
- name: Look for known problems with a version before rolling it out
  automatio.agent.web_search:
    query: "nginx 1.31 regression http2"
  delegate_to: localhost
  run_once: true
  register: found

- name: Show the addresses
  ansible.builtin.debug:
    msg: "{{ found.results | map(attribute='url') | list }}"
"""

RETURN = r"""
results:
  description: The results, best first.
  returned: success
  type: list
  elements: dict
  contains:
    title:
      description: Title of the result.
      type: str
    url:
      description: Address of the page.
      type: str
    description:
      description: Short preview of the page.
      type: str
    date:
      description: Date of the page, when the search result has one.
      type: str
  sample:
    - title: Example Domain
      url: https://example.com
      description: This domain is for use in documents.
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
            query=dict(type="str", required=True),
            country=dict(type="str"),
            language=dict(type="str"),
            **auth_argument_spec()
        ),
        supports_check_mode=True,
    )
    params = module.params
    try:
        data, credits = AutomatioClient(params).tool(
            "web_search",
            dict(
                query=params["query"],
                country=params["country"],
                language=params["language"],
            ),
        )
    except AutomatioError as error:
        module.fail_json(msg=str(error), http_status=error.status)
    module.exit_json(
        changed=False,
        results=[
            dict((name, item[name]) for name in ("title", "url", "description", "date") if item.get(name))
            for item in data.get("results") or []
            if isinstance(item, dict)
        ],
        credits_charged=credits,
    )


if __name__ == "__main__":
    main()
