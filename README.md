# Automatio collection for Ansible

Modules that give a playbook an AI agent and three small web tools, through the [Automatio](https://automatio.ai) API.

| Module | What it does | Cost |
|---|---|---|
| `automatio.agent.task` | Gives the agent a goal in plain words, waits, and returns the answer | what the task used |
| `automatio.agent.task_info` | Reads a task that was started earlier | free |
| `automatio.agent.web_search` | Searches the web: titles, addresses, previews | 1 credit |
| `automatio.agent.web_page` | Reads a page as Markdown | 1 credit |
| `automatio.agent.web_screenshot` | Takes a picture of a page in a real browser | 2 credits |

## Requirements

- ansible-core 2.17 or newer. No Python packages beyond Ansible.
- An Automatio account and an API key. A new account starts with 1,000 free credits, no card. Create a key at <https://automatio.ai/integrations?tab=api-keys>. For `automatio.agent.task`, allow agent runs on the key.

## Install

```bash
ansible-galaxy collection install git+https://github.com/automatio-co/ansible-collection-automatio-agent.git,v1.0.0
```

## Example: look at a site after a deployment

```yaml
- name: Check the site after a deployment
  hosts: localhost
  gather_facts: false
  module_defaults:
    group/automatio.agent.automatio:
      api_key: "{{ lookup('ansible.builtin.env', 'AUTOMATIO_API_KEY') }}"
  tasks:
    - name: Read the pricing page
      automatio.agent.web_page:
        url: https://www.example.com/pricing
      register: page

    - name: Stop when the new price is not there
      ansible.builtin.assert:
        that: "'$18' in page.content"

    - name: Take a picture of it on a phone
      automatio.agent.web_screenshot:
        url: https://www.example.com/pricing
        device: mobile
      register: shot

    - name: Keep the picture
      ansible.builtin.get_url:
        url: "{{ shot.screenshot_url }}"
        dest: ./pricing-mobile.png
        mode: "0644"
```

## Example: ask before an upgrade

```yaml
    - name: What can break
      automatio.agent.task:
        goal: >-
          Read the release notes of PostgreSQL 18 on postgresql.org.
          List in five short points what can break an application that runs on version 17.
        idempotency_key: postgres-18-notes
      register: notes

    - name: Show it
      ansible.builtin.debug:
        msg: "{{ notes.result }}"
```

`idempotency_key` is your own name for the task. The same name again returns the same task and starts no second one, so a playbook that is run again does not pay twice. Without it, every run starts a new task.

## Good to know

- **Run it once.** The modules do nothing on the managed host. In a play over many hosts, use `delegate_to: localhost` and `run_once: true`, or every host pays for the same call.
- **The key.** Set `api_key`, or the environment variable `AUTOMATIO_API_KEY` on the host the module runs on. Keep it in Ansible Vault. Ansible hides it in its output, and it is sent only to `automatio.ai`.
- **Check mode.** `task` starts nothing in check mode. The three web modules only read, so they run in check mode too, and they are charged there.
- **An answer of an agent is text, not a fact.** Read it before a later step acts on it. For a test that must be exact, use `web_page` and `assert`.
- **When a task takes too long.** `task` fails after `timeout` seconds and returns the `job_id`. The task itself goes on; read it with `task_info`.

What the agent can use is decided by the key. You set that, and the most a key may spend, where you created it.

## Help

Questions and bugs: [issues](https://github.com/automatio-co/ansible-collection-automatio-agent/issues) or support@automatio.ai. The API: <https://automatio.ai/api-docs>.

License: GPL-3.0-or-later, like Ansible itself. Ansible is a trademark of Red Hat, Inc. This collection is made by Automatio and is not affiliated with Red Hat.
