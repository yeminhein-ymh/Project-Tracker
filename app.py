from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
from copy import deepcopy
from datetime import date
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

import pandas as pd
import streamlit as st
from twilio.rest import Client


BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "project_data.json"
APP_STORAGE_DIR = BASE_DIR / "app_storage"
USERS_PATH = APP_STORAGE_DIR / "users.json"
USER_DATA_DIR = APP_STORAGE_DIR / "user_data"
LEGACY_USERS_PATH = BASE_DIR / "users.json"
LEGACY_USER_DATA_DIR = BASE_DIR / "user_data"
PROJECT_STATUSES = ["On track", "At risk", "Blocked", "Completed", "Planning"]
TASK_STATUSES = ["Done", "In progress", "At risk", "Blocked", "Planned", "Not started"]
PRIORITIES = ["High", "Medium", "Low"]
WHATSAPP_DUE_WINDOW_DAYS = 7
DEFAULT_TWILIO_ACCOUNT_SID = "ACa827c9e76dad10649ffef72e601ce887"
DEFAULT_TWILIO_WHATSAPP_FROM = "+14155238886"
DEFAULT_TWILIO_CONTENT_SID = "HXb5b62575e6e4ff6129ad7c8efe1f983e"
STATUS_STYLES = {
    "At risk": "background-color: #FDE2E2; color: #B42318; font-weight: 700;",
    "Blocked": "background-color: #FDE2E2; color: #B42318; font-weight: 700;",
    "Not started": "background-color: #FEF3C7; color: #92400E; font-weight: 700;",
    "Planned": "background-color: #DBEAFE; color: #1D4ED8; font-weight: 700;",
    "In progress": "background-color: #BFDBFE; color: #1E40AF; font-weight: 700;",
    "Done": "background-color: #DCFCE7; color: #166534; font-weight: 700;",
}


def load_users() -> dict:
    APP_STORAGE_DIR.mkdir(exist_ok=True)
    if not USERS_PATH.exists() and LEGACY_USERS_PATH.exists():
        with LEGACY_USERS_PATH.open("r", encoding="utf-8") as file:
            legacy_users = json.load(file)
        save_users(legacy_users)
    if not USERS_PATH.exists():
        return {}
    with USERS_PATH.open("r", encoding="utf-8") as file:
        return json.load(file)


def save_users(users: dict) -> None:
    APP_STORAGE_DIR.mkdir(exist_ok=True)
    with USERS_PATH.open("w", encoding="utf-8") as file:
        json.dump(users, file, indent=2)


def user_storage_key(email: str) -> str:
    normalized = normalize_email(email)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def user_projects_path(email: str) -> Path:
    USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
    key = user_storage_key(email)
    path = USER_DATA_DIR / f"{key}_projects.json"
    legacy_path = LEGACY_USER_DATA_DIR / f"{key}_projects.json"
    if not path.exists() and legacy_path.exists():
        with legacy_path.open("r", encoding="utf-8") as file:
            projects = json.load(file)
        with path.open("w", encoding="utf-8") as file:
            json.dump(projects, file, indent=2)
    return path


def normalize_email(email: str) -> str:
    return email.strip().lower()


def is_valid_email(email: str) -> bool:
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email.strip()))


def hash_password(password: str, salt: str | None = None) -> dict:
    password_salt = salt or secrets.token_hex(16)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        password_salt.encode("utf-8"),
        260_000,
    ).hex()
    return {"salt": password_salt, "password_hash": password_hash}


def verify_password(password: str, stored_user: dict) -> bool:
    if not stored_user:
        return False
    calculated = hash_password(password, stored_user.get("salt", ""))
    return hmac.compare_digest(calculated["password_hash"], stored_user.get("password_hash", ""))


def create_user(email: str, display_name: str, password: str) -> tuple[bool, str]:
    normalized = normalize_email(email)
    if not is_valid_email(normalized):
        return False, "A valid email address is required."
    if len(password) < 6:
        return False, "Password must be at least 6 characters."

    users = load_users()
    if normalized in users:
        return False, "This email is already registered."

    users[normalized] = {
        "email": normalized,
        "display_name": display_name.strip() or normalized,
        **hash_password(password),
    }
    save_users(users)
    load_projects(normalized)
    return True, "User registered successfully. You can log in now."


def login_user(email: str, password: str) -> tuple[bool, str]:
    normalized = normalize_email(email)
    users = load_users()
    stored_user = users.get(normalized)
    if not verify_password(password, stored_user):
        return False, "Invalid email or password."
    st.session_state.authenticated = True
    st.session_state.email = normalized
    st.session_state.display_name = stored_user.get("display_name", normalized)
    return True, "Logged in."


def logout_user() -> None:
    for key in ("authenticated", "email", "username", "display_name", "selected_project_id"):
        st.session_state.pop(key, None)
    st.rerun()


def render_auth_page() -> bool:
    if st.session_state.get("authenticated"):
        return True

    users_exist = bool(load_users())
    st.markdown('<div class="auth-panel">', unsafe_allow_html=True)
    st.title("Project Tracker Login")
    st.caption("Register or sign in to access the project dashboard.")
    with st.expander("Storage status"):
        st.write(f"Users file: `{USERS_PATH}`")
        st.write(f"Users saved: `{len(load_users())}`")
        st.write(f"Per-user data folder: `{USER_DATA_DIR}`")
        st.caption(
            "If this is running on Streamlit Cloud, local JSON files can be reset when the app is redeployed or restarted. "
            "For permanent cloud login/data storage, connect a database such as Supabase or Postgres."
        )

    if users_exist:
        login_tab, register_tab = st.tabs(["Login", "Register"])
    else:
        st.info("No users exist yet. Create the first user account.")
        login_tab, register_tab = None, st.container()

    if login_tab:
        with login_tab:
            with st.form("login_form"):
                email = st.text_input("Email", key="login_email")
                password = st.text_input("Password", type="password", key="login_password")
                submitted = st.form_submit_button("Login", type="primary")
                if submitted:
                    ok, message = login_user(email, password)
                    if ok:
                        st.success(message)
                        st.rerun()
                    else:
                        st.error(message)

    with register_tab:
        with st.form("register_form"):
            display_name = st.text_input("Display name")
            email = st.text_input("Email")
            password = st.text_input("Password", type="password")
            confirm_password = st.text_input("Confirm password", type="password")
            submitted = st.form_submit_button("Register", type="primary")
            if submitted:
                if password != confirm_password:
                    st.error("Passwords do not match.")
                else:
                    ok, message = create_user(email, display_name, password)
                    if ok:
                        st.success(message)
                        if not users_exist:
                            ok, _ = login_user(email, password)
                            if ok:
                                st.rerun()
                    else:
                        st.error(message)

    st.markdown("</div>", unsafe_allow_html=True)
    return False


def default_project() -> dict:
    return {
        "id": f"project-{uuid4().hex[:8]}",
        "project_code": "",
        "name": "New Project",
        "client": "",
        "project_type": "",
        "location": "",
        "owner": "",
        "status": "Planning",
        "due": str(date.today()),
        "priority": "Medium",
        "budget_m": 0.0,
        "committed_m": 0.0,
        "forecast_m": 0.0,
        "overview": "",
        "tasks": [],
        "major_tasks": [],
    }


def seed_data() -> list[dict]:
    return [
        {
            "id": "denka",
            "project_code": "25010",
            "name": "25010 Denka Tuas South",
            "client": "Denka Singapore",
            "project_type": "Chemical Plant",
            "location": "Tuas South",
            "owner": "Ye Min Hein",
            "status": "On track",
            "due": "2026-08-28",
            "priority": "High",
            "budget_m": 24.5,
            "committed_m": 16.8,
            "forecast_m": 22.7,
            "overview": "Engineering, procurement, installation, and handover tracking for the Denka Tuas South package.",
            "tasks": [
                {"task": "Project kickoff and baseline schedule", "owner": "PM", "due": "2026-05-24", "status": "Done", "completion": 100, "notes": ""},
                {"task": "Material submittal approval", "owner": "Design", "due": "2026-06-07", "status": "In progress", "completion": 70, "notes": "Client review"},
                {"task": "Procurement release", "owner": "Procurement", "due": "2026-06-18", "status": "In progress", "completion": 52, "notes": ""},
                {"task": "Site access and permit coordination", "owner": "Site", "due": "2026-06-21", "status": "At risk", "completion": 38, "notes": "Permit window"},
            ],
            "major_tasks": [
                {"major_task": "Engineering design package", "owner": "Design", "next_due": "2026-06-14", "status": "In progress", "blocker": "Client drawing markups", "completion": 68},
                {"major_task": "Procurement and fabrication", "owner": "Procurement", "next_due": "2026-07-03", "status": "In progress", "blocker": "Vendor lead time", "completion": 49},
                {"major_task": "Site installation", "owner": "Site", "next_due": "2026-08-10", "status": "Planned", "blocker": "Permit window", "completion": 28},
                {"major_task": "Commissioning and handover", "owner": "QA/QC", "next_due": "2026-08-28", "status": "Not started", "blocker": "None", "completion": 8},
            ],
        },
        {
            "id": "singport",
            "project_code": "24038",
            "name": "24038 SingPort Retrofit",
            "client": "SingPort Operations",
            "project_type": "Retrofit",
            "location": "Pasir Panjang",
            "owner": "Alicia Tan",
            "status": "At risk",
            "due": "2026-07-12",
            "priority": "Medium",
            "budget_m": 18.2,
            "committed_m": 12.1,
            "forecast_m": 19.4,
            "overview": "Retrofit workstream for operational facilities with live-site access constraints and phased commissioning.",
            "tasks": [
                {"task": "Existing condition survey", "owner": "Site", "due": "2026-05-22", "status": "Done", "completion": 100, "notes": ""},
                {"task": "Shutdown method statement", "owner": "PM", "due": "2026-05-31", "status": "At risk", "completion": 44, "notes": "Operations review"},
                {"task": "Panel delivery", "owner": "Procurement", "due": "2026-06-10", "status": "Blocked", "completion": 30, "notes": "Supplier confirmation"},
            ],
            "major_tasks": [
                {"major_task": "Survey and design validation", "owner": "Site", "next_due": "2026-05-29", "status": "In progress", "blocker": "None", "completion": 82},
                {"major_task": "Procurement", "owner": "Procurement", "next_due": "2026-06-10", "status": "Blocked", "blocker": "Supplier confirmation", "completion": 30},
                {"major_task": "Installation", "owner": "Site", "next_due": "2026-07-01", "status": "Planned", "blocker": "Shutdown approval", "completion": 14},
            ],
        },
    ]


def load_template_projects() -> list[dict]:
    if not DATA_PATH.exists():
        with DATA_PATH.open("w", encoding="utf-8") as file:
            json.dump(seed_data(), file, indent=2)
    with DATA_PATH.open("r", encoding="utf-8") as file:
        return json.load(file)


def load_projects(email: str | None = None) -> list[dict]:
    if not email:
        return load_template_projects()

    path = user_projects_path(email)
    if not path.exists():
        with path.open("w", encoding="utf-8") as file:
            json.dump(load_template_projects(), file, indent=2)
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def save_projects(projects: list[dict], email: str | None = None) -> None:
    path = user_projects_path(email or st.session_state.get("email", "")) if (email or st.session_state.get("email")) else DATA_PATH
    path.parent.mkdir(exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        json.dump(projects, file, indent=2)


def ensure_state() -> None:
    email = st.session_state.get("email", "")
    data_path = user_projects_path(email) if email else DATA_PATH
    if not data_path.exists():
        load_projects(email)
    data_mtime = data_path.stat().st_mtime if data_path.exists() else 0
    if (
        "projects" not in st.session_state
        or st.session_state.get("data_mtime") != data_mtime
        or st.session_state.get("data_path") != str(data_path)
    ):
        st.session_state.projects = load_projects(email)
        st.session_state.data_mtime = data_path.stat().st_mtime if data_path.exists() else data_mtime
        st.session_state.data_path = str(data_path)
    project_ids = {project.get("id") for project in st.session_state.projects}
    if (
        "selected_project_id" not in st.session_state
        or st.session_state.get("selected_project_id") not in project_ids
    ) and st.session_state.projects:
        st.session_state.selected_project_id = st.session_state.projects[0]["id"]


def project_progress(project: dict) -> int:
    source = project.get("major_tasks") or project.get("tasks") or []
    if not source:
        return 0
    return round(sum(int(item.get("completion", 0) or 0) for item in source) / len(source))


def money(value: float) -> str:
    return f"${float(value or 0):,.2f}"


def style_status_tables(df: pd.DataFrame) -> pd.io.formats.style.Styler:
    status_columns = [column for column in ("status", "Status") if column in df.columns]

    def style_cell(value: object) -> str:
        return STATUS_STYLES.get(str(value), "")

    return df.style.map(style_cell, subset=status_columns)


def as_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return date.today()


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


def clean_records(df: pd.DataFrame, columns: list[str]) -> list[dict]:
    cleaned = df.fillna("").to_dict("records")
    rows = []
    for row in cleaned:
        if not any(str(row.get(column, "")).strip() for column in columns):
            continue
        if "completion" in row:
            row["completion"] = max(0, min(100, int(row.get("completion") or 0)))
        rows.append(row)
    return rows


def editable_table(records: list[dict], columns: list[str], text_columns: list[str]) -> pd.DataFrame:
    df = pd.DataFrame(records, columns=columns)
    for column in text_columns:
        if column not in df.columns:
            df[column] = ""
        df[column] = df[column].fillna("").astype(str)
    if "completion" in df.columns:
        df["completion"] = pd.to_numeric(df["completion"], errors="coerce").fillna(0).astype(int)
    return df


def find_project(project_id: str) -> dict:
    return next(project for project in st.session_state.projects if project["id"] == project_id)


def inject_styles() -> None:
    st.markdown(
        """
        <style>
        .stApp { background: #ffffff; }
        [data-testid="stSidebar"] { background: #fbfbfa; border-right: 1px solid #e4e5e0; }
        .block-container { max-width: 1500px; padding-top: 1.4rem; }
        h1, h2, h3 { letter-spacing: 0; }
        .muted { color: #767872; font-size: 0.88rem; }
        .label { color: #767872; font-size: 0.72rem; font-weight: 750; text-transform: uppercase; }
        .status-pill { display: inline-flex; min-height: 24px; align-items: center; padding: 0 8px; border-radius: 999px; font-size: 12px; font-weight: 700; }
        .on-track, .in-progress, .done, .completed { background: #dff2ed; color: #2b8a78; }
        .at-risk, .planned, .planning { background: #fff0d6; color: #b7791f; }
        .blocked { background: #f9e1e1; color: #b45353; }
        .meta-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: .65rem; margin: .75rem 0 1rem; }
        .meta-item { border: 1px solid #e4e5e0; border-radius: 8px; padding: .75rem; background: #fff; }
        .meta-item span { display: block; color: #767872; font-size: .78rem; }
        .meta-item strong { display: block; margin-top: .18rem; font-size: .95rem; }
        div[data-testid="stMetric"] { border: 1px solid #e4e5e0; border-radius: 8px; padding: .85rem .95rem; background: #fff; box-shadow: 0 12px 26px rgba(31,31,29,.055); }
        .stDataFrame { border: 1px solid #e4e5e0; border-radius: 8px; overflow: hidden; }
        .auth-panel {
          max-width: 520px;
          margin: 6vh auto 0;
          padding: 1.25rem;
          border: 1px solid #e4e5e0;
          border-radius: 8px;
          background: #ffffff;
          box-shadow: 0 16px 34px rgba(31,31,29,.07);
        }
        div[data-testid="stTabs"] {
          margin-top: 0.35rem;
          margin-bottom: 1rem;
        }
        div[data-testid="stTabs"] [role="tablist"] {
          gap: 0.25rem;
          border: 1px solid #dfe8e2;
          border-radius: 8px;
          background: #fbfdfb;
          padding: 0.35rem 0.35rem 0;
          overflow: visible;
        }
        div[data-testid="stTabs"] [role="tab"] {
          min-height: 46px;
          padding: 0 1.35rem;
          color: #5d6860;
          font-weight: 650;
          border-bottom: 3px solid transparent;
          border-radius: 7px 7px 0 0;
        }
        div[data-testid="stTabs"] [role="tab"][aria-selected="true"] {
          color: #236b54;
          background: #eef8f1;
          border-bottom-color: #77b88c;
        }
        div[data-testid="stTabs"] [role="tab"]:hover {
          color: #236b54;
          background: #f5fbf6;
        }
        [data-baseweb="tag"] {
          background-color: #eef8f1 !important;
          border: 1px solid #b9dcc5 !important;
          color: #236b54 !important;
          border-radius: 8px !important;
        }
        [data-baseweb="tag"] span {
          color: #236b54 !important;
        }
        [data-baseweb="tag"] svg {
          color: #236b54 !important;
          fill: #236b54 !important;
        }
        [data-testid="stMultiSelect"] div[role="combobox"] {
          border-color: #dfe8e2 !important;
          border-radius: 8px !important;
        }
        [data-testid="stMultiSelect"] div[role="combobox"]:focus-within {
          border-color: #77b88c !important;
          box-shadow: 0 0 0 1px #77b88c !important;
        }
        [data-testid="stRadio"] label {
          align-items: center;
        }
        [data-testid="stRadio"] label > div:first-child {
          border-color: #b9dcc5 !important;
        }
        [data-testid="stRadio"] label [data-testid="stMarkdownContainer"] p {
          color: #343a36;
          font-weight: 500;
        }
        [data-testid="stRadio"] label:has(input:checked) > div:first-child {
          background-color: #77b88c !important;
          border-color: #77b88c !important;
        }
        [data-testid="stRadio"] label:has(input:checked) [data-testid="stMarkdownContainer"] p {
          color: #236b54;
          font-weight: 700;
        }
        [data-baseweb="menu"] [role="option"][aria-selected="true"] {
          background-color: #eef8f1 !important;
          color: #236b54 !important;
        }
        [data-baseweb="menu"] [role="option"]:hover {
          background-color: #f5fbf6 !important;
          color: #236b54 !important;
        }
        @media (max-width: 900px) { .meta-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
        </style>
        """,
        unsafe_allow_html=True,
    )


def status_badge(status: str) -> str:
    class_name = status.lower().replace(" ", "-")
    return f'<span class="status-pill {class_name}">{status}</span>'


def project_dataframe(projects: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Project": project["name"],
                "Code": project["project_code"],
                "Client": project["client"],
                "Status": project["status"],
                "Owner": project["owner"],
                "Due": project["due"],
                "Priority": project["priority"],
                "Budget": money(project["budget_m"]),
                "Committed": money(project["committed_m"]),
                "Forecast": money(project["forecast_m"]),
                "Progress %": project_progress(project),
            }
            for project in projects
        ]
    )


def portfolio_tasks() -> list[dict]:
    rows = []
    for project in st.session_state.projects:
        for task in project.get("tasks", []):
            rows.append({"Project": project["name"], **task})
    return rows


def portfolio_major_tasks() -> list[dict]:
    rows = []
    for project in st.session_state.projects:
        for task in project.get("major_tasks", []):
            rows.append({"Project": project["name"], **task})
    return rows


def whatsapp_url(phone: str, message: str) -> str:
    clean_phone = "".join(character for character in str(phone or "") if character.isdigit())
    encoded_message = quote(message)
    if clean_phone:
        return f"https://wa.me/{clean_phone}?text={encoded_message}"
    return f"https://wa.me/?text={encoded_message}"


def twilio_is_configured() -> bool:
    return bool(os.environ.get("TWILIO_AUTH_TOKEN"))


def twilio_content_variables(row: dict) -> str:
    return json.dumps({"1": row["Due"], "2": row["Item"]})


def send_twilio_whatsapp(row: dict) -> str:
    account_sid = os.environ.get("TWILIO_ACCOUNT_SID", DEFAULT_TWILIO_ACCOUNT_SID)
    auth_token = os.environ.get("TWILIO_AUTH_TOKEN", "")
    from_phone = os.environ.get("TWILIO_WHATSAPP_FROM", DEFAULT_TWILIO_WHATSAPP_FROM)
    content_sid = os.environ.get("TWILIO_CONTENT_SID", DEFAULT_TWILIO_CONTENT_SID)
    clean_phone = "".join(character for character in str(row.get("Phone", "")) if character.isdigit())
    if not clean_phone:
        raise ValueError("No WhatsApp phone number is saved for this reminder.")
    if not auth_token:
        raise ValueError("TWILIO_AUTH_TOKEN is not set.")

    client = Client(account_sid, auth_token)
    message = client.messages.create(
        from_=f"whatsapp:{from_phone}",
        content_sid=content_sid,
        content_variables=twilio_content_variables(row),
        to=f"whatsapp:+{clean_phone}",
    )
    return message.sid


def clean_twilio_error(error: Exception) -> str:
    message = re.sub(r"\x1b\[[0-9;]*m", "", str(error))
    if "could not find a Channel with the specified From address" in message:
        return (
            "Twilio could not find a WhatsApp channel for the configured From number. "
            "Use +14155238886 for Twilio Sandbox, or use a WhatsApp sender approved in your Twilio account."
        )
    return message


def due_whatsapp_rows(days_ahead: int, include_done: bool = False) -> list[dict]:
    rows = []
    for project in st.session_state.projects:
        for task in project.get("tasks", []):
            days = days_until(task.get("due", ""))
            if days is None or days > days_ahead or (task.get("status") == "Done" and not include_done):
                continue
            phone = task.get("phone", "")
            rows.append(
                {
                    "Project": project["name"],
                    "Type": "Task",
                    "Item": task.get("task", ""),
                    "Owner": task.get("owner", ""),
                    "Phone": phone,
                    "WhatsApp": "Ready" if phone else "No phone",
                    "Due": task.get("due", ""),
                    "Status": task.get("status", ""),
                    "Completion %": task.get("completion", 0),
                    "Due status": due_label(task.get("due", "")),
                    "Message": (
                        f"Project reminder: {project['name']}\n"
                        f"Task: {task.get('task', '')}\n"
                        f"Due: {task.get('due', '')} ({due_label(task.get('due', ''))})\n"
                        f"Status: {task.get('status', '')}\n"
                        f"Completion: {task.get('completion', 0)}%\n"
                        "Please update the task status and next action."
                    ),
                }
            )
        for task in project.get("major_tasks", []):
            days = days_until(task.get("next_due", ""))
            if days is None or days > days_ahead or (task.get("status") == "Done" and not include_done):
                continue
            phone = task.get("phone", "")
            rows.append(
                {
                    "Project": project["name"],
                    "Type": "Major Task",
                    "Item": task.get("major_task", ""),
                    "Owner": task.get("owner", ""),
                    "Phone": phone,
                    "WhatsApp": "Ready" if phone else "No phone",
                    "Due": task.get("next_due", ""),
                    "Status": task.get("status", ""),
                    "Completion %": task.get("completion", 0),
                    "Due status": due_label(task.get("next_due", "")),
                    "Message": (
                        f"Project reminder: {project['name']}\n"
                        f"Major task: {task.get('major_task', '')}\n"
                        f"Next due: {task.get('next_due', '')} ({due_label(task.get('next_due', ''))})\n"
                        f"Status: {task.get('status', '')}\n"
                        f"Completion: {task.get('completion', 0)}%\n"
                        f"Blocker: {task.get('blocker', 'None')}\n"
                        "Please update the major task status and next action."
                    ),
                }
            )
    return sorted(rows, key=lambda row: (row["Due"], row["Project"], row["Type"]))


def render_whatsapp_reminders() -> None:
    st.subheader("WhatsApp Due Messages")
    st.info(
        "WhatsApp does not allow this app to auto-send from a personal number. "
        "Use Twilio to send automatically, or use the buttons below to open WhatsApp with the reminder message prepared."
    )
    if twilio_is_configured():
        st.success("Twilio is configured. You can send WhatsApp template messages from this panel.")
    else:
        st.warning("Set TWILIO_AUTH_TOKEN before using Twilio Send. Manual WhatsApp links still work.")
    c1, c2 = st.columns([0.55, 0.45])
    days_ahead = c1.slider("Show items due within days", 0, 30, WHATSAPP_DUE_WINDOW_DAYS)
    include_done = c2.checkbox("Include Done items for testing", value=False)
    rows = due_whatsapp_rows(days_ahead, include_done=include_done)
    if not rows:
        st.success("No open tasks or major tasks are due in this window.")
        return

    st.caption("After editing a phone number, click Save task table or Save major task table first. Use country code format, for example 6589447433.")
    reminder_df = pd.DataFrame(rows)
    st.dataframe(
        style_status_tables(reminder_df[["Project", "Type", "Item", "Owner", "Phone", "WhatsApp", "Due", "Due status", "Status", "Completion %"]]),
        use_container_width=True,
        hide_index=True,
        column_config={"Completion %": st.column_config.ProgressColumn("Completion", min_value=0, max_value=100, format="%d%%")},
    )

    for index, row in enumerate(rows, start=1):
        with st.expander(f"{row['Due status']} - {row['Project']} - {row['Item']}"):
            st.text_area("Message", row["Message"], height=150, key=f"wa_message_{index}")
            if row["Phone"]:
                if st.button("Send via Twilio", key=f"twilio_send_{index}", type="primary"):
                    try:
                        sid = send_twilio_whatsapp(row)
                        st.success(f"Sent via Twilio. Message SID: {sid}")
                    except Exception as error:
                        st.error(f"Twilio send failed: {clean_twilio_error(error)}")
                st.link_button("Open WhatsApp Message", whatsapp_url(row["Phone"], row["Message"]))
            else:
                st.warning("No WhatsApp phone number saved for this row. Add one in Edit Data, then save the table.")
                st.link_button("Open WhatsApp Without Number", whatsapp_url("", row["Message"]))

    with st.expander("Automatic WhatsApp sending setup"):
        st.markdown(
            """
            This panel is informational. To actually send automatically, the app or scheduled script must run with Twilio credentials.

            Local Windows setup:
            """
        )
        st.code(
            '''$env:TWILIO_AUTH_TOKEN="paste_your_real_twilio_auth_token_here"
$env:TWILIO_ACCOUNT_SID="ACa827c9e76dad10649ffef72e601ce887"
$env:TWILIO_WHATSAPP_FROM="+14155238886"
$env:TWILIO_CONTENT_SID="HXb5b62575e6e4ff6129ad7c8efe1f983e"''',
            language="powershell",
        )
        st.markdown(
            """
            Streamlit Cloud setup:
            Add the same values in **App settings -> Secrets**:
            """
        )
        st.code(
            """TWILIO_AUTH_TOKEN = "paste_your_real_twilio_auth_token_here"
TWILIO_ACCOUNT_SID = "ACa827c9e76dad10649ffef72e601ce887"
TWILIO_WHATSAPP_FROM = "+14155238886"
TWILIO_CONTENT_SID = "HXb5b62575e6e4ff6129ad7c8efe1f983e"
""",
            language="toml",
        )
        st.markdown(
            """
            Then schedule this command once per day on Windows Task Scheduler:
            """
        )
        st.code(
            r'''C:\Users\Ye Min Hein\AppData\Local\Python\pythoncore-3.14-64\python.exe "C:\Users\Ye Min Hein\Documents\Codex\2026-05-19\i-would-like-to-create-the\send_whatsapp_reminders.py"''',
            language="powershell",
        )
        st.caption(
            "The script sends only due-today or overdue open items with phone numbers, and logs what it sent in "
            "whatsapp_sent_log.json to avoid duplicate sends on the same day."
        )
        st.markdown(
            """

            Common causes if it still does not send:
            - The phone number must include country code, for example `6589447433`.
            - In Twilio Sandbox, the recipient must first join your sandbox.
            - Your Content SID template must be approved and its variables must match `{{1}}` and `{{2}}`.
            - The item must be due today or overdue, not only due in the future.
            """
        )


def render_sidebar() -> list[dict]:
    st.sidebar.title("Project Tracker")
    st.sidebar.caption("Editable Streamlit workspace")
    signed_in_label = st.session_state.get("display_name") or st.session_state.get("email") or "User"
    st.sidebar.success(f"Signed in as {signed_in_label}")
    st.sidebar.caption(f"Data file: {Path(st.session_state.get('data_path', '')).name if st.session_state.get('data_path') else 'loading...'}")
    if st.sidebar.button("Logout"):
        logout_user()

    query = st.sidebar.text_input("Search", placeholder="Project, client, owner...")
    statuses = st.sidebar.multiselect("Project status", PROJECT_STATUSES, default=PROJECT_STATUSES)

    filtered = []
    for project in st.session_state.projects:
        haystack = " ".join(
            [project["name"], project["client"], project["owner"], project["project_code"], project["status"]]
        ).lower()
        if project["status"] in statuses and (not query or query.lower() in haystack):
            filtered.append(project)

    if not filtered:
        st.sidebar.warning("No projects match the filters.")
        filtered = st.session_state.projects

    names = [project["name"] for project in filtered]
    selected = find_project(st.session_state.selected_project_id)
    default_index = names.index(selected["name"]) if selected["name"] in names else 0
    selected_name = st.sidebar.radio("Projects", names, index=default_index)
    st.session_state.selected_project_id = next(project["id"] for project in filtered if project["name"] == selected_name)

    st.sidebar.divider()
    st.sidebar.caption("Progress")
    for project in st.session_state.projects:
        st.sidebar.progress(project_progress(project) / 100, text=f"{project['project_code']} {project['name']} - {project_progress(project)}%")

    return filtered


def render_dashboard(filtered: list[dict], selected: dict) -> None:
    projects = st.session_state.projects
    progress_values = [project_progress(project) for project in projects]
    overall_progress = round(sum(progress_values) / len(progress_values)) if progress_values else 0
    tasks = portfolio_tasks()
    major_tasks = portfolio_major_tasks()
    risky_tasks = [task for task in tasks if task.get("status") in {"At risk", "Blocked"}]

    st.markdown('<p class="label">Portfolio Summary</p>', unsafe_allow_html=True)
    st.title("Project and Task Dashboard")

    metric_cols = st.columns([1.3, 1, 1, 1, 1])
    metric_cols[0].metric("Overall project progress", f"{overall_progress}%")
    metric_cols[0].progress(overall_progress / 100)
    metric_cols[1].metric("Projects", len(projects), f"{len(filtered)} visible")
    metric_cols[2].metric("Tasks", len(tasks))
    metric_cols[3].metric("Major tasks", len(major_tasks))
    metric_cols[4].metric("At risk / blocked", len(risky_tasks))

    st.subheader("Project Summary")
    st.dataframe(
        style_status_tables(project_dataframe(filtered)),
        use_container_width=True,
        hide_index=True,
        column_config={"Progress %": st.column_config.ProgressColumn("Progress", min_value=0, max_value=100, format="%d%%")},
    )

    st.subheader("Task Summary")
    task_df = pd.DataFrame(tasks)
    if task_df.empty:
        st.info("No tasks yet.")
    else:
        st.dataframe(
            style_status_tables(task_df[["Project", "task", "owner", "due", "status", "completion"]]),
            use_container_width=True,
            hide_index=True,
            column_config={"completion": st.column_config.ProgressColumn("Completion", min_value=0, max_value=100, format="%d%%")},
        )

    st.subheader("Major Task Summary")
    major_df = pd.DataFrame(major_tasks)
    if major_df.empty:
        st.info("No major tasks yet.")
    else:
        st.dataframe(
            style_status_tables(major_df[["Project", "major_task", "owner", "next_due", "status", "blocker", "completion"]]),
            use_container_width=True,
            hide_index=True,
            column_config={"completion": st.column_config.ProgressColumn("Completion", min_value=0, max_value=100, format="%d%%")},
        )

    render_whatsapp_reminders()
    render_project_detail(selected)


def render_project_detail(project: dict) -> None:
    st.markdown("---")
    progress = project_progress(project)
    st.markdown('<p class="label">Individual Project</p>', unsafe_allow_html=True)
    title_cols = st.columns([0.75, 0.25])
    title_cols[0].header(project["name"])
    title_cols[1].markdown(status_badge(project["status"]), unsafe_allow_html=True)
    st.progress(progress / 100, text=f"Overall project progress - {progress}%")
    st.write(project.get("overview", ""))
    st.markdown(
        f"""
        <div class="meta-grid">
          <div class="meta-item"><span>Project code</span><strong>{project['project_code']}</strong></div>
          <div class="meta-item"><span>Owner</span><strong>{project['owner']}</strong></div>
          <div class="meta-item"><span>Client</span><strong>{project['client']}</strong></div>
          <div class="meta-item"><span>Due date</span><strong>{project['due']}</strong></div>
          <div class="meta-item"><span>Project type</span><strong>{project['project_type']}</strong></div>
          <div class="meta-item"><span>Location</span><strong>{project['location']}</strong></div>
          <div class="meta-item"><span>Budget</span><strong>{money(project['budget_m'])}</strong></div>
          <div class="meta-item"><span>Committed</span><strong>{money(project['committed_m'])}</strong></div>
          <div class="meta-item"><span>Forecast</span><strong>{money(project['forecast_m'])}</strong></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    overview_tab, tasks_tab, major_tab = st.tabs(["Project Overview", "Tasks", "Major Tasks"])
    with overview_tab:
        st.dataframe(
            style_status_tables(pd.DataFrame(project.get("major_tasks", []))),
            use_container_width=True,
            hide_index=True,
            column_config={"completion": st.column_config.ProgressColumn("Completion", min_value=0, max_value=100, format="%d%%")},
        )
    with tasks_tab:
        st.dataframe(
            style_status_tables(pd.DataFrame(project.get("tasks", []))),
            use_container_width=True,
            hide_index=True,
            column_config={"completion": st.column_config.ProgressColumn("Completion", min_value=0, max_value=100, format="%d%%")},
        )
    with major_tab:
        st.dataframe(
            style_status_tables(pd.DataFrame(project.get("major_tasks", []))),
            use_container_width=True,
            hide_index=True,
            column_config={"completion": st.column_config.ProgressColumn("Completion", min_value=0, max_value=100, format="%d%%")},
        )


def save_and_refresh(message: str) -> None:
    save_projects(st.session_state.projects)
    st.success(message)
    st.rerun()


def render_edit_project(project: dict) -> None:
    st.subheader("Edit Selected Project")
    st.caption("Changes are saved to project_data.json.")

    with st.form("project_profile_form"):
        c1, c2, c3 = st.columns(3)
        name = c1.text_input("Project name", project["name"])
        project_code = c2.text_input("Project code", project["project_code"])
        owner = c3.text_input("Owner / manager", project["owner"])

        c4, c5, c6 = st.columns(3)
        client = c4.text_input("Client", project["client"])
        project_type = c5.text_input("Project type", project["project_type"])
        location = c6.text_input("Location", project["location"])

        c7, c8, c9, c10 = st.columns(4)
        status = c7.selectbox("Status", PROJECT_STATUSES, index=PROJECT_STATUSES.index(project["status"]) if project["status"] in PROJECT_STATUSES else 0)
        priority = c8.selectbox("Priority", PRIORITIES, index=PRIORITIES.index(project["priority"]) if project["priority"] in PRIORITIES else 1)
        due = c9.date_input("Due date", as_date(project["due"]))
        budget_m = c10.number_input("Budget $", min_value=0.0, value=float(project["budget_m"]), step=0.01, format="%.2f")

        c11, c12 = st.columns(2)
        committed_m = c11.number_input("Committed $", min_value=0.0, value=float(project["committed_m"]), step=0.01, format="%.2f")
        forecast_m = c12.number_input("Forecast $", min_value=0.0, value=float(project["forecast_m"]), step=0.01, format="%.2f")
        overview = st.text_area("Project overview", project["overview"], height=110)

        if st.form_submit_button("Save project profile", type="primary"):
            project.update(
                {
                    "name": name,
                    "project_code": project_code,
                    "owner": owner,
                    "client": client,
                    "project_type": project_type,
                    "location": location,
                    "status": status,
                    "priority": priority,
                    "due": str(due),
                    "budget_m": budget_m,
                    "committed_m": committed_m,
                    "forecast_m": forecast_m,
                    "overview": overview,
                }
            )
            save_and_refresh("Project profile saved.")

    edit_tasks(project)


def edit_tasks(project: dict) -> None:
    st.markdown("### Editable Tasks")
    task_df = editable_table(
        project.get("tasks", []),
        ["task", "owner", "phone", "due", "status", "completion", "notes"],
        ["task", "owner", "phone", "due", "status", "notes"],
    )
    edited_tasks = st.data_editor(
        task_df,
        key=f"tasks_editor_{project['id']}",
        use_container_width=True,
        num_rows="dynamic",
        column_config={
            "task": st.column_config.TextColumn("Task", required=True),
            "owner": st.column_config.TextColumn("Owner"),
            "phone": st.column_config.TextColumn("WhatsApp phone", help="Optional. Use country code, for example 6591234567."),
            "due": st.column_config.TextColumn("Due date"),
            "status": st.column_config.SelectboxColumn("Status", options=TASK_STATUSES, required=True),
            "completion": st.column_config.NumberColumn("Completion %", min_value=0, max_value=100, step=1, required=True),
            "notes": st.column_config.TextColumn("Notes"),
        },
    )
    if st.button("Save task table", type="primary"):
        project["tasks"] = clean_records(edited_tasks, ["task", "owner", "phone", "due", "status", "notes"])
        save_and_refresh("Tasks saved.")

    st.markdown("### Editable Major Tasks")
    major_df = editable_table(
        project.get("major_tasks", []),
        ["major_task", "owner", "phone", "next_due", "status", "blocker", "completion"],
        ["major_task", "owner", "phone", "next_due", "status", "blocker"],
    )
    edited_major = st.data_editor(
        major_df,
        key=f"major_editor_{project['id']}",
        use_container_width=True,
        num_rows="dynamic",
        column_config={
            "major_task": st.column_config.TextColumn("Major Task", required=True),
            "owner": st.column_config.TextColumn("Owner"),
            "phone": st.column_config.TextColumn("WhatsApp phone", help="Optional. Use country code, for example 6591234567."),
            "next_due": st.column_config.TextColumn("Next due"),
            "status": st.column_config.SelectboxColumn("Status", options=TASK_STATUSES, required=True),
            "blocker": st.column_config.TextColumn("Blocker"),
            "completion": st.column_config.NumberColumn("Completion %", min_value=0, max_value=100, step=1, required=True),
        },
    )
    if st.button("Save major task table", type="primary"):
        project["major_tasks"] = clean_records(edited_major, ["major_task", "owner", "phone", "next_due", "status", "blocker"])
        save_and_refresh("Major tasks saved.")


def render_add_project() -> None:
    st.subheader("Add New Project")
    with st.form("add_project_form", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        name = c1.text_input("Project name", placeholder="25099 New Project")
        project_code = c2.text_input("Project code", placeholder="25099")
        owner = c3.text_input("Owner / manager")

        c4, c5, c6 = st.columns(3)
        client = c4.text_input("Client")
        project_type = c5.text_input("Project type")
        location = c6.text_input("Location")

        c7, c8, c9 = st.columns(3)
        status = c7.selectbox("Status", PROJECT_STATUSES, index=PROJECT_STATUSES.index("Planning"))
        priority = c8.selectbox("Priority", PRIORITIES, index=1)
        due = c9.date_input("Due date", date.today())
        overview = st.text_area("Project overview")

        submitted = st.form_submit_button("Add project", type="primary")
        if submitted:
            if not name.strip():
                st.error("Project name is required.")
                return
            project = default_project()
            project.update(
                {
                    "name": name.strip(),
                    "project_code": project_code.strip(),
                    "owner": owner.strip(),
                    "client": client.strip(),
                    "project_type": project_type.strip(),
                    "location": location.strip(),
                    "status": status,
                    "priority": priority,
                    "due": str(due),
                    "overview": overview.strip(),
                }
            )
            st.session_state.projects.append(project)
            st.session_state.selected_project_id = project["id"]
            save_and_refresh("New project added.")


def render_data_tools() -> None:
    st.subheader("Data Tools")
    st.caption("These tools affect only the currently signed-in user's project data.")
    st.code(st.session_state.get("data_path", ""), language="text")
    st.download_button(
        "Download my project data",
        data=json.dumps(st.session_state.projects, indent=2),
        file_name=f"{user_storage_key(st.session_state.get('email', 'user'))}_projects.json",
        mime="application/json",
    )
    uploaded = st.file_uploader("Replace data from JSON", type=["json"])
    if uploaded and st.button("Import uploaded JSON", type="primary"):
        imported = json.loads(uploaded.read().decode("utf-8"))
        if not isinstance(imported, list):
            st.error("JSON must be a list of projects.")
            return
        st.session_state.projects = imported
        if imported:
            st.session_state.selected_project_id = imported[0]["id"]
        save_and_refresh("Imported project data.")

    if st.button("Reset my data to template"):
        st.session_state.projects = deepcopy(load_template_projects())
        st.session_state.selected_project_id = st.session_state.projects[0]["id"]
        save_and_refresh("Your project data was reset to the template.")


def render_editor(selected: dict) -> None:
    edit_tab, add_tab, tools_tab = st.tabs(["Edit Current Project", "Add Project", "Data Tools"])
    with edit_tab:
        render_edit_project(selected)
    with add_tab:
        render_add_project()
    with tools_tab:
        render_data_tools()


def main() -> None:
    st.set_page_config(page_title="Project Tracker Dashboard", page_icon="PT", layout="wide")
    inject_styles()
    if not render_auth_page():
        return

    ensure_state()

    filtered = render_sidebar()
    selected = find_project(st.session_state.selected_project_id)

    dashboard_tab, editor_tab = st.tabs(["Dashboard", "Edit Data"])
    with dashboard_tab:
        render_dashboard(filtered, selected)
    with editor_tab:
        render_editor(selected)


if __name__ == "__main__":
    main()
