from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

from twilio.rest import Client


BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "project_data.json"
USER_DATA_DIR = BASE_DIR / "user_data"
SENT_LOG_PATH = BASE_DIR / "whatsapp_sent_log.json"
DEFAULT_ACCOUNT_SID = "ACa827c9e76dad10649ffef72e601ce887"
DEFAULT_WHATSAPP_FROM = "+14155238886"
DEFAULT_CONTENT_SID = "HXb5b62575e6e4ff6129ad7c8efe1f983e"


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
                    "project": project.get("name", ""),
                    "item": task.get("task", ""),
                    "due": due,
                    "due_text": due_label(due),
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
                    "project": project.get("name", ""),
                    "item": task.get("major_task", ""),
                    "due": due,
                    "due_text": due_label(due),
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


def project_data_sources() -> list[Path]:
    sources = []
    if USER_DATA_DIR.exists():
        sources.extend(sorted(USER_DATA_DIR.glob("*_projects.json")))
    if not sources and DATA_PATH.exists():
        sources.append(DATA_PATH)
    return sources


def content_variables(message: dict) -> str:
    return json.dumps({"1": message["due"], "2": message["item"]})


def twilio_send(message: dict) -> str:
    account_sid = os.environ.get("TWILIO_ACCOUNT_SID", DEFAULT_ACCOUNT_SID)
    auth_token = os.environ.get("TWILIO_AUTH_TOKEN", "")
    from_phone = os.environ.get("TWILIO_WHATSAPP_FROM", DEFAULT_WHATSAPP_FROM)
    content_sid = os.environ.get("TWILIO_CONTENT_SID", DEFAULT_CONTENT_SID)
    if not account_sid or not auth_token or not from_phone:
        raise RuntimeError("Missing TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, or TWILIO_WHATSAPP_FROM.")

    client = Client(account_sid, auth_token)
    sent_message = client.messages.create(
        from_=f"whatsapp:{from_phone}",
        content_sid=content_sid,
        content_variables=content_variables(message),
        to=f"whatsapp:+{message['to']}",
    )
    return sent_message.sid


def main() -> None:
    sent_log = load_json(SENT_LOG_PATH, {})
    today_key = str(date.today())
    sent_today = set(sent_log.get(today_key, []))

    messages = []
    for source in project_data_sources():
        projects = load_json(source, [])
        for message in due_messages(projects, days_ahead=0, include_done=False):
            message["key"] = f"{source.stem}|{message['key']}"
            messages.append(message)

    sent_count = 0
    skipped_count = 0
    for message in messages:
        if message["key"] in sent_today:
            skipped_count += 1
            continue
        sid = twilio_send(message)
        sent_today.add(message["key"])
        sent_count += 1
        print(f"Sent {message['key']} to +{message['to']} ({sid})")

    sent_log[today_key] = sorted(sent_today)
    save_json(SENT_LOG_PATH, sent_log)
    print(f"Done. Sent: {sent_count}. Skipped already sent today: {skipped_count}.")


if __name__ == "__main__":
    main()
