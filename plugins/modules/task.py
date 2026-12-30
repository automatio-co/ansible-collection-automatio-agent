#!/usr/bin/python

# Copyright (c) 2026 Automatio
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import annotations

DOCUMENTATION = r"""
module: task
short_description: Give a task to Automatio's AI agent
version_added: 1.0.0
description:
  - Starts a task for the agent from a goal in plain words, waits for it and returns the answer.
  - The agent searches the web, reads pages and uses the tools the API key allows.
author:
  - Automatio (@automatio-co)
extends_documentation_fragment:
  - automatio.agent.auth
options:
  goal:
    description:
      - What the agent should do, in plain words. At most 25,000 characters.
    type: str
    required: true
  idempotency_key:
    description:
      - A value of your own for this task. The same value again returns the same task and starts no second one,
        so a playbook that is run again after a lost connection does not pay twice.
      - Without it, every run of the playbook starts a new task.
    type: str
  conversation_id:
    description:
      - The RV(job_id) of an earlier task, to continue its conversation.
    type: str
  model:
    description:
      - A model id from C(https://automatio.ai/api/v1/catalog). Without it, the task runs on the default model of the key's owner.
    type: str
  wait:
    description:
      - Whether to wait until the task has ended. With V(false) the module returns at once, and
        M(automatio.agent.task_info) reads the answer later.
    type: bool
    default: true
  timeout:
    description:
      - The most seconds to wait. The module fails after that; the task itself goes on.
    type: int
    default: 600
  poll_interval:
    description:
      - Seconds between two looks at the task.
    type: int
    default: 5
attributes:
  check_mode:
    support: full
    description: In check mode no task is started and nothing is charged.
  diff_mode:
    support: none
    description: Returns the changes a module makes.
seealso:
  - module: automatio.agent.task_info
"""

EXAMPLES = r"""
- name: Ask what changes in the next version before the upgrade
  automatio.agent.task:
    goal: >-
      Read the release notes of PostgreSQL 18 on postgresql.org.
      List in five short points what can break an application that runs on version 17.
    idempotency_key: "postgres-18-notes-{{ ansible_facts['date_time']['date'] }}"
  delegate_to: localhost
  run_once: true
  register: notes

- name: Show the answer
  ansible.builtin.debug:
    msg: "{{ notes.result }}"

- name: Start a long task and go on with the play
  automatio.agent.task:
    goal: Compare the prices of three object storage providers for 10 TB, with the address of each source.
    wait: false
  delegate_to: localhost
  run_once: true
  register: prices
"""

RETURN = r"""
job_id:
  description: The id of the task.
  returned: when a task was started
  type: str
  sample: 3b0f6c1e-0000-4000-8000-000000000000
status:
  description: V(running), V(awaiting_input), V(completed), V(failed) or V(cancelled).
  returned: when a task was started
  type: str
  sample: completed
result:
  description: The agent's answer.
  returned: when the task has ended
  type: str
  sample: "1. Page checksums are on by default ..."
stopped_early:
  description: Why a completed task ended before the agent was done, for example V(credit_limit). Empty when it ended by itself.
  returned: when the task has ended
  type: str
  sample: credit_limit
result_withheld:
  description: Why the API holds the answer back, for example V(google_data). The owner of the key reads it in Automatio.
  returned: when the task has ended
  type: str
  sample: google_data
question:
  description: What the agent asks for, when it waits for an answer.
  returned: when the status is V(awaiting_input)
  type: str
  sample: Which region do you mean?
credits_spent:
  description: Credits the task has cost so far.
  returned: when the module waited
  type: float
  sample: 42
model:
  description: The model the task ran on.
  returned: when a task was started
  type: str
  sample: zai/glm-5.3-flash
"""

import time
import uuid

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.automatio.agent.plugins.module_utils.api import (
    AutomatioClient,
    AutomatioError,
    auth_argument_spec,
    task_result,
)


def wait_for_end(client, job_id, timeout, poll_interval, sleep=time.sleep, now=time.monotonic):
    """The task once it is no longer running, or None when the time is over."""
    end = now() + timeout
    while True:
        task = client.get_task(job_id)
        if task.get("status") != "running":
            return task
        left = end - now()
        if left <= 0:
            return None
        sleep(min(max(poll_interval, 1), left))


def main():
    module = AnsibleModule(
        argument_spec=dict(
            goal=dict(type="str", required=True),
            idempotency_key=dict(type="str", no_log=False),
            conversation_id=dict(type="str"),
            model=dict(type="str"),
            wait=dict(type="bool", default=True),
            timeout=dict(type="int", default=600),
            poll_interval=dict(type="int", default=5),
            **auth_argument_spec()
        ),
        supports_check_mode=True,
    )
    params = module.params
    if not params["goal"].strip():
        module.fail_json(msg="goal is empty.")
    if module.check_mode:
        module.exit_json(changed=True, msg="Check mode: no task was started.")

    found = {}
    try:
        client = AutomatioClient(params)
        started = client.start_task(
            params["goal"],
            params["idempotency_key"] or str(uuid.uuid4()),
            conversation_id=params["conversation_id"],
            model=params["model"],
        )
        job_id = started.get("jobId")
        if not job_id:
            raise AutomatioError("Automatio started no task.")
        found = dict(job_id=job_id, status=started.get("status"), model=started.get("model"))
        if not params["wait"]:
            module.exit_json(changed=True, **found)
        task = wait_for_end(client, job_id, params["timeout"], params["poll_interval"])
    except AutomatioError as error:
        module.fail_json(msg=str(error), http_status=error.status, changed=bool(found), **found)

    if task is None:
        module.fail_json(
            msg="The task still runs after %s seconds. Read it later with automatio.agent.task_info and this job_id."
            % params["timeout"],
            changed=True,
            **found
        )
    found = task_result(task)
    if found["status"] == "awaiting_input":
        module.fail_json(
            msg="The agent waits for an answer: %s. Put the answer into the goal and run it again." % found["question"],
            changed=True,
            **found
        )
    if found["status"] != "completed":
        module.fail_json(msg="The task ended with the status %s." % found["status"], changed=True, **found)
    if found["stopped_early"]:
        module.warn("The task ended before the agent was done (%s)." % found["stopped_early"])
    if found["result_withheld"]:
        module.warn("The API holds this answer back (%s). Read it in Automatio." % found["result_withheld"])
    module.exit_json(changed=True, **found)


if __name__ == "__main__":
    main()
