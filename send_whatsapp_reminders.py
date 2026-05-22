from __future__ import annotations

import base64
import json
import os
from datetime import date
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "project_data.json"
SENT_LOG_PATH = BASE_DIR / "whatsapp_sent_log.json"


def load_json(path: Path, fallback):
    if not path.exists():
        return fallback
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def save_json(path: Path, data) -> None:
    with path.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=2)


def days_until(value: str) -> int | None:
    try:
        return (date.fromisoformat(str(value)) - date.today()).days
    except (TypeError, ValueError):
        return None


def due_label(value: str) -> str:
    days = days_until(value)
    if days is None:
        return "No valid due date"
    if days < 0:
        return f"Overdue by {abs(days)} day{'s' if abs(days) != 1 else ''}"
    if days == 0:
        return "Due today"
    return f"Due in {days} day{'s' if days != 1 else ''}"


def clean_phone(value: str) -> str:
    return "".join(character for character in str(value or "") if character.isdigit())


def due_messages(projects: list[dict], days_ahead: int = 0, include_done: bool = False) -> list[dict]:
    messages = []
    for project in projects:
        for index, task in enumerate(project.get("tasks", [])):
            due = task.get("due", "")
            days = days_until(due)
            phone = clean_phone(task.get("phone", ""))
            if days is None or days > days_ahead or not phone:
                continue
            if task.get("status") == "Done" and not include_done:
                continue
            messages.append(
                {
                    "key": f"{project.get('id')}|task|{index}|{due}",
                    "to": phone,
                    "body": (
                        f"Project reminder: {project.get('name', '')}\n"
                        f"Task: {task.get('task', '')}\n"
                        f"Due: {due} ({due_label(due)})\n"
                        f"Status: {task.get('status', '')}\n"
                        f"Completion: {task.get('completion', 0)}%\n"
                        "Please update the task status and next action."
                    ),
                }
            )

        for index, task in enumerate(project.get("major_tasks", [])):
            due = task.get("next_due", "")
            days = days_until(due)
            phone = clean_phone(task.get("phone", ""))
            if days is None or days > days_ahead or not phone:
                continue
            if task.get("status") == "Done" and not include_done:
                continue
            messages.append(
                {
                    "key": f"{project.get('id')}|major|{index}|{due}",
                    "to": phone,
                    "body": (
                        f"Project reminder: {project.get('name', '')}\n"
                        f"Major task: {task.get('major_task', '')}\n"
                        f"Next due: {due} ({due_label(due)})\n"
                        f"Status: {task.get('status', '')}\n"
                        f"Completion: {task.get('completion', 0)}%\n"
                        f"Blocker: {task.get('blocker', 'None')}\n"
                        "Please update the major task status and next action."
                    ),
                }
            )
    return messages


def twilio_send(to_phone: str, body: str) -> str:
    account_sid = os.environ.get("TWILIO_ACCOUNT_SID", "")
    auth_token = os.environ.get("TWILIO_AUTH_TOKEN", "")
    from_phone = os.environ.get("TWILIO_WHATSAPP_FROM", "")
    if not account_sid or not auth_token or not from_phone:
        raise RuntimeError("Missing TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, or TWILIO_WHATSAPP_FROM.")

    payload = urlencode(
        {
            "From": f"whatsapp:{from_phone}",
            "To": f"whatsapp:+{to_phone}",
            "Body": body,
        }
    ).encode("utf-8")
    auth = base64.b64encode(f"{account_sid}:{auth_token}".encode("utf-8")).decode("ascii")
    request = Request(
        f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json",
        data=payload,
        headers={
            "Authorization": f"Basic {auth}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    with urlopen(request, timeout=30) as response:
        data = json.loads(response.read().decode("utf-8"))
    return data.get("sid", "")


def main() -> None:
    projects = load_json(DATA_PATH, [])
    sent_log = load_json(SENT_LOG_PATH, {})
    today_key = str(date.today())
    sent_today = set(sent_log.get(today_key, []))

    messages = due_messages(projects, days_ahead=0, include_done=False)
    sent_count = 0
    skipped_count = 0
    for message in messages:
        if message["key"] in sent_today:
            skipped_count += 1
            continue
        sid = twilio_send(message["to"], message["body"])
        sent_today.add(message["key"])
        sent_count += 1
        print(f"Sent {message['key']} to +{message['to']} ({sid})")

    sent_log[today_key] = sorted(sent_today)
    save_json(SENT_LOG_PATH, sent_log)
    print(f"Done. Sent: {sent_count}. Skipped already sent today: {skipped_count}.")


if __name__ == "__main__":
    main()
