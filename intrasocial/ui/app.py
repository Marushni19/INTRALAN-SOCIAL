"""Responsive, zero-emoji Streamlit web application for IntraSocial."""

from __future__ import annotations

import html
from datetime import datetime
from typing import Any

import streamlit as st

from intrasocial.core.crypto import (
    decrypt_private_key,
    encrypt_private_key,
    generate_identity_keypair,
    public_key_fingerprint,
)
from intrasocial.models.domain import Message, VALID_CATEGORIES
from intrasocial.services.async_client import AsyncIntraSocialClient, run_async
from intrasocial.ui.styles import CUSTOM_CSS

st.set_page_config(
    page_title="IntraSocial - Internal Collaboration",
    layout="centered",
    initial_sidebar_state="collapsed",
)
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def _init_session() -> None:
    defaults: dict[str, Any] = {
        "token": None,
        "user": None,
        "private_key_bytes": None,
        "active_nav": "Feed",
        "feed_items": [],
        "feed_cursor": None,
        "feed_has_more": False,
        "feed_filter_cat": "All",
        "feed_search": "",
        "selected_peer_id": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _format_ts(iso_str: str) -> str:
    try:
        dt = datetime.fromisoformat(iso_str)
        return dt.strftime("%Y-%m-%d %H:%M UTC")
    except ValueError:
        return iso_str


def _badge_class(category: str) -> str:
    mapping = {
        "Announcement": "is-badge-announcement",
        "Engineering": "is-badge-engineering",
        "Operations": "is-badge-operations",
        "General": "is-badge-general",
    }
    return mapping.get(category, "is-badge-general")


def _logout() -> None:
    for key in (
        "token",
        "user",
        "private_key_bytes",
        "feed_items",
        "feed_cursor",
        "feed_has_more",
        "selected_peer_id",
    ):
        st.session_state[key] = [] if key == "feed_items" else None
    st.session_state["feed_has_more"] = False
    st.session_state["active_nav"] = "Feed"
    st.rerun()


def _client() -> AsyncIntraSocialClient:
    return AsyncIntraSocialClient(token=st.session_state.get("token"))


def _render_auth_view() -> None:
    st.markdown(
        """
        <div class="is-welcome-hero">
            <div class="is-hero-orb is-hero-orb-one"></div>
            <div class="is-hero-orb is-hero-orb-two"></div>
            <div class="is-hero-content">
                <div class="is-hero-brand"><span class="is-brand-mark">IS</span> IntraSocial</div>
                <div class="is-hero-kicker">YOUR TEAM. ONE SPACE.</div>
                <h1 class="is-hero-title">Good work starts<br/>with a conversation.</h1>
                <p class="is-hero-copy">Share ideas, celebrate progress, and stay close to your team — all in one private space.</p>
                <div class="is-hero-quote">“Great things happen when teams connect.”</div>
                <div class="is-hero-pills"><span>Team updates</span><span>Private messages</span><span>Built for your network</span></div>
            </div>
            <div class="is-hero-art" aria-hidden="true">
                <div class="is-art-card is-art-card-back"><span class="is-art-dot"></span><span class="is-art-line"></span><span class="is-art-line short"></span></div>
                <div class="is-art-card is-art-card-front"><span class="is-art-avatar">A</span><span class="is-art-line"></span><span class="is-art-line short"></span><span class="is-art-bubble">Nice work, team!</span></div>
                <span class="is-art-sparkle">✦</span><span class="is-art-sparkle sparkle-two">✧</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    tab_login, tab_register = st.tabs(["Sign In", "Create Account"])

    with tab_login:
        with st.form("login_form", clear_on_submit=False):
            username = st.text_input("Username", placeholder="e.g. alex.morgan")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Sign In", use_container_width=True, type="primary")
            if submitted:
                if not username.strip() or not password:
                    st.error("Enter both username and password.")
                else:
                    try:
                        res = run_async(_client().login(username.strip(), password))
                        priv_bytes = decrypt_private_key(res["encrypted_private_key"], password)
                        st.session_state["token"] = res["access_token"]
                        st.session_state["user"] = res["user"]
                        st.session_state["private_key_bytes"] = priv_bytes
                        st.session_state["feed_items"] = []
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Sign in failed: {exc}")

    with tab_register:
        st.caption(
            "Registration generates an X25519 encryption keypair in your session. "
            "The first registered account is assigned the Administrator role."
        )
        with st.form("register_form", clear_on_submit=False):
            reg_username = st.text_input("Username", placeholder="alphanumeric, dots, or underscores")
            reg_display = st.text_input("Full Name", placeholder="e.g. Alex Morgan")
            reg_dept = st.selectbox(
                "Department",
                ["Engineering", "Operations", "Product", "Security", "HR", "General"],
            )
            reg_password = st.text_input("Password (min 6 characters)", type="password")
            reg_confirm = st.text_input("Confirm Password", type="password")
            reg_submit = st.form_submit_button(
                "Create Account", use_container_width=True, type="primary"
            )
            if reg_submit:
                if reg_password != reg_confirm:
                    st.error("Passwords do not match.")
                elif len(reg_password) < 6:
                    st.error("Password must be at least 6 characters.")
                else:
                    try:
                        priv_bytes, pub_b64 = generate_identity_keypair()
                        enc_priv = encrypt_private_key(priv_bytes, reg_password)
                        res = run_async(
                            _client().register(
                                username=reg_username.strip(),
                                display_name=reg_display.strip(),
                                password=reg_password,
                                department=reg_dept,
                                public_key=pub_b64,
                                encrypted_private_key=enc_priv,
                            )
                        )
                        st.session_state["token"] = res["access_token"]
                        st.session_state["user"] = res["user"]
                        st.session_state["private_key_bytes"] = priv_bytes
                        st.session_state["feed_items"] = []
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Registration failed: {exc}")

    _render_brand_footer()


def _render_brand_footer() -> None:
    st.markdown(
        """
        <div class="is-brand-footer">
            <span class="is-footer-mark">IS</span>
            <span>Made for teams that make things happen.</span>
            <span class="is-footer-spark">✦</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_section_banner(section: str) -> None:
    sections = {
        "Feed": ("TEAM FEED", "Your team’s ideas and updates, all in one place.", "feed"),
        "Messages": ("PRIVATE MESSAGES", "Have a focused, private conversation with a teammate.", "messages"),
        "Directory": ("PEOPLE DIRECTORY", "Find your people, their roles, and what they work on.", "directory"),
        "Profile": ("YOUR PROFILE", "Manage your details and account security.", "profile"),
        "Admin": ("ADMIN SPACE", "Manage integrations and review workspace activity.", "admin"),
    }
    eyebrow, description, theme = sections[section]
    st.markdown(
        f"""
        <div class="is-section-banner is-section-{theme}">
            <span class="is-section-mark">{section[:1]}</span>
            <div><div class="is-section-eyebrow">{eyebrow}</div>
            <div class="is-section-title">{section}</div>
            <div class="is-section-copy">{description}</div></div>
            <span class="is-section-deco" aria-hidden="true">✦</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _load_initial_feed(category: str, search: str) -> dict[str, Any]:
    snapshot = run_async(
        _client().fetch_workspace_snapshot(category=category, search=search, limit=8)
    )
    st.session_state["user"] = snapshot["me"]
    st.session_state["feed_items"] = snapshot["feed"]["items"]
    st.session_state["feed_cursor"] = snapshot["feed"]["next_cursor"]
    st.session_state["feed_has_more"] = snapshot["feed"]["has_more"]
    return snapshot


def _render_feed_view(snapshot: dict[str, Any]) -> None:
    user = st.session_state["user"]

    with st.expander("New Post", expanded=True):
        with st.form("new_post_form", clear_on_submit=True):
            col_cat, col_spacer = st.columns([1, 2])
            with col_cat:
                category = st.selectbox("Category", list(VALID_CATEGORIES))
            content = st.text_area(
                "Share an update with your team",
                height=95,
                max_chars=2000,
                placeholder="Write an announcement, technical note, or update...",
            )
            publish = st.form_submit_button("Publish Post", use_container_width=True, type="primary")
            if publish:
                if not content.strip():
                    st.warning("Post content cannot be empty.")
                else:
                    try:
                        run_async(_client().create_post(content=content.strip(), category=category))
                        _load_initial_feed(
                            st.session_state["feed_filter_cat"],
                            st.session_state["feed_search"],
                        )
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

    f_col1, f_col2, f_col3 = st.columns([2, 3, 1])
    with f_col1:
        selected_cat = st.selectbox(
            "Filter Category",
            ["All", *VALID_CATEGORIES],
            index=["All", *VALID_CATEGORIES].index(st.session_state["feed_filter_cat"]),
        )
    with f_col2:
        search_val = st.text_input(
            "Search Feed",
            value=st.session_state["feed_search"],
            placeholder="Keyword, author, or department...",
        )
    with f_col3:
        st.markdown("<div style='height: 1.72rem;'></div>", unsafe_allow_html=True)
        refresh_clicked = st.button("Apply", use_container_width=True)

    if (
        refresh_clicked
        or selected_cat != st.session_state["feed_filter_cat"]
        or search_val != st.session_state["feed_search"]
    ):
        st.session_state["feed_filter_cat"] = selected_cat
        st.session_state["feed_search"] = search_val
        _load_initial_feed(selected_cat, search_val)
        st.rerun()

    items = st.session_state["feed_items"]
    if not items:
        st.info("No posts match the current filter. Publish the first update above.")
        return

    for post in items:
        author_name = html.escape(str(post["author_display_name"]))
        author_user = html.escape(str(post["author_username"]))
        author_dept = html.escape(str(post["author_department"]))
        cat = str(post["category"])
        badge_cls = _badge_class(cat)
        ts = html.escape(_format_ts(str(post["created_at"])))
        body = html.escape(str(post["content"]))

        st.markdown(
            f"""
            <div class="is-card">
                <div class="is-card-header">
                    <div>
                        <span class="is-author-name">{author_name}</span>
                        <span class="is-meta">@{author_user} &middot; {author_dept} &middot; {ts}</span>
                    </div>
                    <span class="is-badge {badge_cls}">{html.escape(cat)}</span>
                </div>
                <div class="is-post-body">{body}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        can_delete = (post["author_id"] == user["id"]) or (user["role"] in ("admin", "moderator"))
        a_col1, a_col2, a_col3 = st.columns([2, 2, 1])
        with a_col1:
            like_label = (
                f"Acknowledged ({post['like_count']})"
                if post["liked_by_me"]
                else f"Acknowledge ({post['like_count']})"
            )
            if st.button(like_label, key=f"like_{post['id']}", use_container_width=True):
                res = run_async(_client().toggle_like(post["id"]))
                post["liked_by_me"] = res["liked_by_me"]
                post["like_count"] = res["like_count"]
                st.rerun()
        with a_col2:
            st.caption(f"Comments: {post['comment_count']}")
        with a_col3:
            if can_delete and st.button("Delete", key=f"del_{post['id']}", use_container_width=True):
                run_async(_client().delete_post(post["id"]))
                _load_initial_feed(
                    st.session_state["feed_filter_cat"],
                    st.session_state["feed_search"],
                )
                st.rerun()

        with st.expander(f"View & Add Comments ({post['comment_count']})", expanded=False):
            for c in post.get("comments", []):
                c_author = html.escape(str(c["author_display_name"]))
                c_user = html.escape(str(c["author_username"]))
                c_time = html.escape(_format_ts(str(c["created_at"])))
                c_text = html.escape(str(c["content"]))
                st.markdown(
                    f"""
                    <div style="padding:0.45rem 0.65rem; border-left:2px solid #CBD5E1; margin-bottom:0.45rem;">
                        <div class="is-meta"><strong>{c_author}</strong> (@{c_user}) &middot; {c_time}</div>
                        <div style="font-size:0.9rem; color:#1E293B; margin-top:0.15rem;">{c_text}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with st.form(f"comment_form_{post['id']}", clear_on_submit=True):
                c_input = st.text_input("Add a comment", placeholder="Write a concise reply...")
                c_submit = st.form_submit_button("Post Comment", use_container_width=True)
                if c_submit and c_input.strip():
                    new_comment = run_async(_client().add_comment(post["id"], c_input.strip()))
                    post.setdefault("comments", []).append(new_comment)
                    post["comment_count"] = len(post["comments"])
                    st.rerun()

    if st.session_state.get("feed_has_more"):
        if st.button("Load Older Posts", use_container_width=True):
            more = run_async(
                _client().fetch_feed_page(
                    cursor_id=st.session_state["feed_cursor"],
                    limit=8,
                    category=st.session_state["feed_filter_cat"],
                    search=st.session_state["feed_search"],
                )
            )
            st.session_state["feed_items"].extend(more["items"])
            st.session_state["feed_cursor"] = more["next_cursor"]
            st.session_state["feed_has_more"] = more["has_more"]
            st.rerun()


def _render_messages_view(snapshot: dict[str, Any]) -> None:
    user = st.session_state["user"]
    priv_bytes = st.session_state.get("private_key_bytes")

    st.markdown(
        """
        <div class="is-e2ee-banner">
            End-to-End Encryption Active &mdash; Messages are encrypted locally with X25519 ECDH,
            HKDF-SHA256, and AES-256-GCM before leaving this device. The server stores only ciphertext.
        </div>
        """,
        unsafe_allow_html=True,
    )

    if priv_bytes is None:
        st.error("Private encryption key is not unlocked in this session. Please sign in again.")
        return

    peers = [u for u in snapshot["users"] if u["id"] != user["id"]]
    if not peers:
        st.info("No other colleagues have registered on this LAN instance yet.")
        return

    peer_map = {u["id"]: u for u in peers}
    peer_ids = list(peer_map.keys())
    default_idx = 0
    if st.session_state.get("selected_peer_id") in peer_map:
        default_idx = peer_ids.index(st.session_state["selected_peer_id"])

    selected_id = st.selectbox(
        "Select Colleague",
        peer_ids,
        index=default_idx,
        format_func=lambda uid: f"{peer_map[uid]['display_name']} (@{peer_map[uid]['username']} - {peer_map[uid]['department']})",
    )
    st.session_state["selected_peer_id"] = selected_id
    peer = peer_map[selected_id]

    col_fp, col_ref = st.columns([4, 1])
    with col_fp:
        st.caption("Peer Public Key Fingerprint (Verify out-of-band)")
        st.markdown(
            f"<div class='is-fingerprint'>{html.escape(peer['key_fingerprint'])}</div>",
            unsafe_allow_html=True,
        )
    with col_ref:
        st.markdown("<div style='height:1.45rem;'></div>", unsafe_allow_html=True)
        if st.button("Refresh", use_container_width=True):
            st.rerun()

    st.divider()

    raw_messages = run_async(_client().fetch_conversation(selected_id))
    if not raw_messages:
        st.caption("No encrypted messages exchanged in this thread yet.")
    else:
        for row in raw_messages:
            msg_obj = Message(
                id=row["id"],
                sender_id=row["sender_id"],
                recipient_id=row["recipient_id"],
                ciphertext=row["ciphertext"],
                nonce=row["nonce"],
                sender_pub_key=row["sender_pub_key"],
                key_version=row["key_version"],
                created_at=row["created_at"],
            )
            try:
                decrypted = msg_obj.decrypt_with_key(priv_bytes, peer["public_key"])
            except Exception:
                decrypted = "[Unable to decrypt with current session key]"

            is_outgoing = row["sender_id"] == user["id"]
            row_cls = "is-msg-row-out" if is_outgoing else "is-msg-row-in"
            bubble_cls = "is-msg-out" if is_outgoing else "is-msg-in"
            safe_text = html.escape(decrypted)
            safe_ts = html.escape(_format_ts(row["created_at"]))
            sender_label = "You" if is_outgoing else html.escape(peer["display_name"])

            st.markdown(
                f"""
                <div class="is-msg-row {row_cls}">
                    <div class="is-msg-bubble {bubble_cls}">{safe_text}</div>
                    <div class="is-msg-time">{sender_label} &middot; {safe_ts}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with st.form("e2ee_send_form", clear_on_submit=True):
        msg_text = st.text_area(
            "Encrypted Message",
            height=80,
            max_chars=4000,
            placeholder=f"Write an encrypted message to {peer['display_name']}...",
        )
        send_clicked = st.form_submit_button("Send Encrypted Message", use_container_width=True, type="primary")
        if send_clicked:
            if not msg_text.strip():
                st.warning("Message cannot be empty.")
            else:
                try:
                    encrypted = Message.create_encrypted(
                        sender_id=user["id"],
                        recipient_id=peer["id"],
                        plaintext=msg_text.strip(),
                        sender_private_bytes=priv_bytes,
                        sender_public_b64=user["public_key"],
                        recipient_public_b64=peer["public_key"],
                    )
                    run_async(
                        _client().send_encrypted_message(
                            recipient_id=encrypted.recipient_id,
                            ciphertext=encrypted.ciphertext,
                            nonce=encrypted.nonce,
                            sender_pub_key=encrypted.sender_pub_key,
                            key_version=encrypted.key_version,
                        )
                    )
                    st.rerun()
                except Exception as exc:
                    st.error(f"Encryption/send failed: {exc}")


def _render_directory_view(snapshot: dict[str, Any]) -> None:
    user = st.session_state["user"]
    search_member = st.text_input("Search Directory", placeholder="Filter by name, role, or department...")
    needle = search_member.strip().lower()

    members = [
        m
        for m in snapshot["users"]
        if not needle
        or needle in f"{m['display_name']} {m['username']} {m['department']} {m['role']}".lower()
    ]

    for member in members:
        name = html.escape(str(member["display_name"]))
        uname = html.escape(str(member["username"]))
        dept = html.escape(str(member["department"]))
        role = html.escape(str(member["role"]).upper())
        bio = html.escape(str(member.get("bio") or "No bio provided."))
        fp = html.escape(str(member["key_fingerprint"]))

        st.markdown(
            f"""
            <div class="is-card">
                <div class="is-card-header">
                    <div>
                        <span class="is-author-name">{name}</span>
                        <span class="is-meta">@{uname} &middot; {dept}</span>
                    </div>
                    <span class="is-badge is-badge-general">{role}</span>
                </div>
                <div class="is-post-body" style="margin-bottom:0.5rem;">{bio}</div>
                <div class="is-fingerprint">Key Fingerprint: {fp}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if member["id"] != user["id"]:
            if st.button(f"Message {member['display_name']}", key=f"dm_jump_{member['id']}"):
                st.session_state["selected_peer_id"] = member["id"]
                st.session_state["active_nav"] = "Messages"
                st.rerun()


def _render_profile_view(snapshot: dict[str, Any]) -> None:
    user = st.session_state["user"]
    status_info = snapshot["status"]

    st.subheader("Profile & Identity Security")
    with st.form("profile_form"):
        display_name = st.text_input("Display Name", value=user["display_name"])
        departments = ["Engineering", "Operations", "Product", "Security", "HR", "General"]
        dept_index = departments.index(user["department"]) if user["department"] in departments else 5
        department = st.selectbox("Department", departments, index=dept_index)
        bio = st.text_area("Bio", value=user.get("bio", ""), max_chars=300, height=85)
        saved = st.form_submit_button("Save Profile", use_container_width=True, type="primary")
        if saved:
            try:
                updated = run_async(
                    _client().update_profile(
                        display_name=display_name,
                        department=department,
                        bio=bio,
                    )
                )
                st.session_state["user"] = updated
                st.success("Profile updated.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    st.markdown("#### Your E2EE Key Fingerprint")
    fp = public_key_fingerprint(user["public_key"])
    st.markdown(f"<div class='is-fingerprint'>{html.escape(fp)}</div>", unsafe_allow_html=True)

    st.markdown("#### LAN Node Status")
    m1, m2, m3 = st.columns(3)
    m1.metric("Active Users", status_info["active_users"])
    m2.metric("Total Posts", status_info["total_posts"])
    m3.metric("Encrypted DMs", status_info["encrypted_messages"])

    lan_ip = html.escape(str(status_info["lan_ip"]))
    ui_url = f"http://{lan_ip}:{int(status_info['ui_port'])}"
    api_docs_url = f"http://{lan_ip}:{int(status_info['api_port'])}/docs"
    st.markdown(
        f"""
        <div class="is-card is-link-card">
            <div class="is-link-card-title">Open IntraSocial on your phone</div>
            <div class="is-meta">Connect your phone to the same Wi-Fi, then tap this link.</div>
            <a class="is-mobile-link" href="{ui_url}" target="_blank" rel="noopener noreferrer">
                <span>Open mobile web app</span><span aria-hidden="true">&#8599;</span>
            </a>
            <div class="is-url-text">{ui_url}</div>
            <div class="is-meta is-link-extra"><strong>REST API Docs:</strong> <a href="{api_docs_url}" target="_blank" rel="noopener noreferrer">{api_docs_url}</a></div>
            <div class="is-meta is-link-extra"><strong>Cipher Suite:</strong> {html.escape(str(status_info['e2ee_cipher']))}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if st.button("Sign Out", use_container_width=True):
        _logout()


def _render_admin_view() -> None:
    user = st.session_state["user"]
    st.subheader("LAN Integrations & Security Audit")

    data = run_async(_client().fetch_webhooks_and_audit())
    webhooks = data["webhooks"]
    audit_logs = data["audit_logs"]

    if user["role"] == "admin":
        with st.expander("Register Outbound LAN Webhook", expanded=False):
            with st.form("webhook_form", clear_on_submit=True):
                name = st.text_input("Integration Name", placeholder="e.g. Ops Status Monitor")
                target_url = st.text_input("Target URL", placeholder="http://192.168.1.50:9000/hook")
                secret = st.text_input("HMAC Signing Secret (Optional)", type="password")
                submitted = st.form_submit_button("Add Webhook", use_container_width=True, type="primary")
                if submitted:
                    try:
                        run_async(_client().create_webhook(name, target_url, "post.created", secret))
                        st.success("Webhook registered.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

    st.markdown("#### Active Webhooks")
    if not webhooks:
        st.caption("No outbound webhooks configured.")
    else:
        for hook in webhooks:
            h_col1, h_col2 = st.columns([4, 1])
            with h_col1:
                st.markdown(
                    f"""
                    <div class="is-card">
                        <div class="is-author-name">{html.escape(str(hook['name']))}</div>
                        <div class="is-meta">{html.escape(str(hook['event_type']))} &rarr; {html.escape(str(hook['target_url']))}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with h_col2:
                if user["role"] == "admin" and st.button(
                    "Remove", key=f"del_hook_{hook['id']}", use_container_width=True
                ):
                    run_async(_client().delete_webhook(hook["id"]))
                    st.rerun()

    st.markdown("#### Recent Security Audit Log")
    if not audit_logs:
        st.caption("No audit events recorded yet.")
    else:
        for entry in audit_logs[:20]:
            st.markdown(
                f"<div class='is-meta' style='padding:0.25rem 0; border-bottom:1px solid #F1F5F9;'>"
                f"<strong>{html.escape(str(entry['action']))}</strong> &middot; "
                f"@{html.escape(str(entry['username']))} &middot; "
                f"{html.escape(_format_ts(str(entry['created_at'])))}</div>",
                unsafe_allow_html=True,
            )


def main() -> None:
    _init_session()

    if not st.session_state.get("token") or not st.session_state.get("user"):
        _render_auth_view()
        return

    try:
        snapshot = _load_initial_feed(
            st.session_state["feed_filter_cat"],
            st.session_state["feed_search"],
        )
    except Exception as exc:
        st.error(f"Session expired or API unreachable: {exc}")
        if st.button("Return to Sign In"):
            _logout()
        return

    user = st.session_state["user"]
    st.markdown(
        f"""
        <div class="is-header">
            <div>
                <p class="is-brand-title">IntraSocial</p>
                <p class="is-brand-sub">LAN Internal Network &middot; E2EE Messaging Enabled</p>
            </div>
            <span class="is-user-chip">{html.escape(user['display_name'])} ({html.escape(user['role'].upper())})</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div class="is-quote-strip">
            <span class="is-quote-icon">✦</span>
            <span><strong>Share a little. Achieve a lot.</strong><small>Good teams grow through great conversations.</small></span>
            <span class="is-quote-decoration">✧</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    nav_options = ["Feed", "Messages", "Directory", "Profile"]
    if user["role"] in ("admin", "moderator"):
        nav_options.append("Admin")

    nav_cols = st.columns(len(nav_options))
    for idx, label in enumerate(nav_options):
        btn_type = "primary" if st.session_state["active_nav"] == label else "secondary"
        if nav_cols[idx].button(label, key=f"nav_{label}", use_container_width=True, type=btn_type):
            st.session_state["active_nav"] = label
            st.rerun()

    st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)

    active = st.session_state["active_nav"]
    _render_section_banner(active)
    if active == "Feed":
        _render_feed_view(snapshot)
    elif active == "Messages":
        _render_messages_view(snapshot)
    elif active == "Directory":
        _render_directory_view(snapshot)
    elif active == "Profile":
        _render_profile_view(snapshot)
    elif active == "Admin" and user["role"] in ("admin", "moderator"):
        _render_admin_view()

    _render_brand_footer()


if __name__ == "__main__":
    main()
