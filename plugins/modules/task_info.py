#!/usr/bin/python

# Copyright (c) 2026 Automatio
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: task_info
short_description: Read the state and the answer of a task
version_added: 1.0.0
description:
  - Reads a task that M(automatio.agent.task) started. It costs nothing.
author:
  - Automatio (@automatio-co)
extends_documentation_fragment:
  - automatio.agent.auth
options:
  job_id:
    description:
      - The RV(automatio.agent.task#module:job_id) of the task.
    type: str
    required: true
attributes:
  check_mode:
    support: full
    description: Only reads, so it runs in check mode too.
  diff_mode:
    support: none
    description: Returns the changes a module makes.
seealso:
  - module: automatio.agent.task
"""

EXAMPLES = r"""
- name: Wait for a task that an earlier step started
  automatio.agent.task_info:
    job_id: "{{ prices.job_id }}"
  delegate_to: localhost
  run_once: true
  register: answer
  until: answer.status != "running"
  retries: 60
  delay: 10
"""

RETURN = r"""
job_id:
  description: The id of the task.
  returned: success
  type: str
  sample: 3b0f6c1e-0000-4000-8000-000000000000
status:
  description: V(running), V(awaiting_input), V(completed), V(failed) or V(cancelled).
  returned: success
  type: str
  sample: completed
result:
  description: The agent's answer, once the task has ended.
  returned: success
  type: str
  sample: "Provider A: 23 dollars a month (https://example.com/pricing)"
stopped_early:
  description: Why a completed task ended before the agent was done, for example V(credit_limit). Empty when it ended by itself.
  returned: success
  type: str
  sample: credit_limit
result_withheld:
  description: Why the API holds the answer back, for example V(google_data).
  returned: success
  type: str
  sample: google_data
question:
  description: What the agent asks for, when it waits for an answer.
  returned: success
  type: str
  sample: Which region do you mean?
credits_spent:
  description: Credits the task has cost so far.
  returned: success
  type: float
  sample: 42
model:
  description: The model the task ran on.
  returned: success
  type: str
  sample: zai/glm-5.3-flash
"""

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.automatio.agent.plugins.module_utils.api import (
    AutomatioClient,
    AutomatioError,
    auth_argument_spec,
    task_result,
)


def main():
    module = AnsibleModule(
        argument_spec=dict(job_id=dict(type="str", required=True), **auth_argument_spec()),
        supports_check_mode=True,
    )
    try:
        task = AutomatioClient(module.params).get_task(module.params["job_id"])
    except AutomatioError as error:
        module.fail_json(msg=str(error), http_status=error.status)
    module.exit_json(changed=False, **task_result(task))


if __name__ == "__main__":
    main()
