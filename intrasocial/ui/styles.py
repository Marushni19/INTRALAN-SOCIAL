"""Responsive, mobile-friendly, zero-emoji CSS for the IntraSocial Streamlit UI."""

CUSTOM_CSS = """
<style>
    :root {
        color-scheme: light;
        --is-ink: #172554;
        --is-muted: #64748B;
        --is-blue: #4F46E5;
        --is-purple: #7C3AED;
        --is-line: #E2E8F0;
    }
    [data-testid="stAppViewContainer"] {
        background:
            radial-gradient(ellipse at 8% 0%, rgba(129, 140, 248, 0.15), transparent 32rem),
            radial-gradient(ellipse at 100% 12%, rgba(56, 189, 248, 0.12), transparent 28rem),
            #F6F8FC;
    }
    [data-testid="stMain"] { background: transparent; }
    .is-welcome-hero {
        position: relative;
        display: flex;
        align-items: center;
        justify-content: space-between;
        min-height: 335px;
        overflow: hidden;
        isolation: isolate;
        margin: 0.1rem 0 1.15rem;
        padding: 2rem 2.2rem;
        border: 1px solid rgba(255,255,255,0.65);
        border-radius: 24px;
        background: linear-gradient(118deg, #312E81 0%, #5B4CE2 56%, #8B5CF6 100%);
        box-shadow: 0 18px 40px rgba(67, 56, 202, 0.22);
        color: white;
    }
    .is-hero-content { position: relative; z-index: 2; max-width: 510px; }
    .is-hero-brand { display:flex; align-items:center; gap:0.55rem; color:white; font-size:1.08rem; font-weight:750; }
    .is-brand-mark, .is-footer-mark {
        display:inline-flex; align-items:center; justify-content:center;
        width:32px; height:32px; border-radius:11px;
        background:rgba(255,255,255,0.2); color:white; font-size:0.76rem; font-weight:800;
        border:1px solid rgba(255,255,255,0.3);
    }
    .is-hero-kicker { margin-top:1.25rem; color:#C7D2FE; font-size:0.72rem; font-weight:750; letter-spacing:0.16em; }
    .is-hero-title { margin:0.45rem 0 0.65rem !important; color:white !important; font-size:clamp(2rem, 4.2vw, 3rem) !important; font-weight:800 !important; line-height:1.06 !important; letter-spacing:-0.045em !important; }
    .is-hero-copy { max-width:450px; margin:0; color:#E0E7FF; font-size:0.98rem; line-height:1.55; }
    .is-hero-quote { margin-top:0.8rem; color:white; font-size:0.87rem; font-style:italic; font-weight:600; }
    .is-hero-pills { display:flex; flex-wrap:wrap; gap:0.4rem; margin-top:1rem; }
    .is-hero-pills span { padding:0.3rem 0.6rem; border:1px solid rgba(255,255,255,0.25); border-radius:999px; background:rgba(255,255,255,0.1); color:#F8FAFC; font-size:0.7rem; }
    .is-hero-orb { position:absolute; z-index:-1; border-radius:50%; background:rgba(255,255,255,0.08); }
    .is-hero-orb-one { width:280px; height:280px; right:13%; top:-145px; }
    .is-hero-orb-two { width:390px; height:390px; right:-85px; bottom:-255px; }
    .is-hero-art { position:relative; width:225px; height:210px; flex:0 0 225px; margin:0 2.2rem 0 1rem; }
    .is-art-card { position:absolute; width:180px; height:120px; padding:1rem; border:1px solid rgba(255,255,255,0.75); border-radius:17px; background:rgba(255,255,255,0.94); box-shadow:0 18px 38px rgba(24,24,78,0.22); }
    .is-art-card-back { top:13px; left:34px; transform:rotate(8deg); opacity:0.7; }
    .is-art-card-front { top:48px; left:2px; transform:rotate(-5deg); }
    .is-art-avatar { display:inline-flex; align-items:center; justify-content:center; width:26px; height:26px; margin-right:0.45rem; border-radius:9px; background:#C4B5FD; color:#4C1D95; font-size:0.75rem; font-weight:800; vertical-align:middle; }
    .is-art-line { display:inline-block; width:76px; height:7px; margin:0.22rem 0; border-radius:9px; background:#C7D2FE; vertical-align:middle; }
    .is-art-dot { display:inline-block; width:11px; height:11px; margin-right:0.5rem; border-radius:50%; background:#34D399; vertical-align:middle; }
    .is-art-line.short { display:block; width:54%; margin-left:2.1rem; background:#E2E8F0; }
    .is-art-bubble { display:inline-block; margin:0.75rem 0 0 1rem; padding:0.45rem 0.65rem; border-radius:10px 10px 10px 3px; background:#EEF2FF; color:#4338CA; font-size:0.68rem; font-weight:700; }
    .is-art-sparkle { position:absolute; top:3px; right:4px; color:#FDE68A; font-size:1.7rem; }
    .is-art-sparkle.sparkle-two { top:auto; right:auto; bottom:0; left:11px; color:#BAE6FD; font-size:1.3rem; }
    .is-brand-footer { display:flex; align-items:center; justify-content:center; gap:0.6rem; margin:2rem 0 0.3rem; padding:0.9rem 0.5rem; border-top:1px solid #E2E8F0; color:#64748B; font-size:0.8rem; text-align:center; }
    .is-footer-mark { width:23px; height:23px; border:0; border-radius:8px; background:linear-gradient(135deg,#4F46E5,#8B5CF6); font-size:0.58rem; }
    .is-footer-spark { color:#7C3AED; font-size:0.9rem; }
    .is-quote-strip { display:flex; align-items:center; gap:0.7rem; position:relative; overflow:hidden; margin:-0.25rem 0 1rem; padding:0.75rem 1rem; border:1px solid #DDD6FE; border-radius:14px; background:linear-gradient(100deg,#F5F3FF,#EFF6FF 72%,#F0FDFA); color:#4338CA; }
    .is-quote-icon { display:inline-flex; align-items:center; justify-content:center; flex:0 0 31px; height:31px; border-radius:10px; background:#E0E7FF; color:#6D28D9; font-size:1rem; }
    .is-quote-strip strong { display:block; font-size:0.86rem; }
    .is-quote-strip small { display:block; margin-top:0.12rem; color:#64748B; font-size:0.72rem; }
    .is-quote-decoration { margin-left:auto; padding-right:0.35rem; color:#A78BFA; font-size:1.45rem; }
    .is-section-banner { --section-a:#4F46E5; --section-b:#7C3AED; position:relative; display:flex; align-items:center; gap:0.9rem; overflow:hidden; margin:0.2rem 0 1.15rem; padding:1.05rem 1.2rem; border:1px solid rgba(255,255,255,.7); border-radius:17px; background:linear-gradient(112deg,var(--section-a),var(--section-b)); color:white; box-shadow:0 9px 22px color-mix(in srgb,var(--section-a) 22%,transparent); }
    .is-section-feed { --section-a:#2563EB; --section-b:#06B6D4; }
    .is-section-messages { --section-a:#7C3AED; --section-b:#DB2777; }
    .is-section-directory { --section-a:#059669; --section-b:#14B8A6; }
    .is-section-profile { --section-a:#EA580C; --section-b:#F59E0B; }
    .is-section-admin { --section-a:#334155; --section-b:#6366F1; }
    .is-section-mark { display:flex; align-items:center; justify-content:center; flex:0 0 43px; height:43px; border:1px solid rgba(255,255,255,.33); border-radius:14px; background:rgba(255,255,255,.17); color:white; font-size:1.25rem; font-weight:800; }
    .is-section-eyebrow { color:rgba(255,255,255,.78); font-size:0.63rem; font-weight:750; letter-spacing:.15em; }
    .is-section-title { color:white; font-size:1.23rem; font-weight:800; line-height:1.3; }
    .is-section-copy { color:rgba(255,255,255,.9); font-size:0.78rem; }
    .is-section-deco { position:absolute; right:1.2rem; top:.45rem; color:rgba(255,255,255,.3); font-size:2.8rem; }

    /* Page container and responsive width */
    .block-container {
        max-width: 900px !important;
        padding-top: 2rem !important;
        padding-bottom: 3rem !important;
        padding-left: 1.25rem !important;
        padding-right: 1.25rem !important;
    }

    /* Hide default Streamlit hamburger & footer for clean corporate UI */
    #MainMenu { visibility: hidden; }
    footer { visibility: hidden; }
    header[data-testid="stHeader"] {
        background: rgba(248, 250, 252, 0.9);
        backdrop-filter: blur(6px);
    }

    /* Brand header bar */
    .is-header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 0.75rem;
        padding: 1.15rem 1.35rem;
        background: linear-gradient(120deg, #FFFFFF 0%, #EEF2FF 70%, #E0F2FE 100%);
        border: 1px solid #D8DEFA;
        border-radius: 18px;
        margin-bottom: 1.2rem;
        box-shadow: 0 8px 24px rgba(54, 69, 130, 0.08);
    }
    .is-brand-title {
        font-size: 1.5rem;
        font-weight: 800;
        color: #3730A3;
        letter-spacing: -0.02em;
        margin: 0;
    }
    .is-brand-sub {
        font-size: 0.82rem;
        color: #475569;
        margin: 0;
    }
    .is-user-chip {
        font-size: 0.82rem;
        font-weight: 600;
        color: #1E293B;
        background: #F1F5F9;
        border: 1px solid #CBD5E1;
        padding: 0.3rem 0.65rem;
        border-radius: 999px;
    }

    /* Cards */
    .is-card {
        background: linear-gradient(145deg, #FFFFFF 0%, #FBFCFF 100%);
        border: 1px solid #E0E7FF;
        border-left: 4px solid #818CF8;
        border-radius: 16px;
        padding: 1rem 1.15rem;
        margin-bottom: 0.85rem;
        box-shadow: 0 7px 20px rgba(49, 46, 129, 0.075);
        transition: transform 140ms ease, box-shadow 140ms ease;
    }
    .is-card:hover { transform:translateY(-2px); box-shadow:0 11px 25px rgba(49,46,129,.11); }
    .is-card-header {
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        gap: 0.5rem;
        flex-wrap: wrap;
        margin-bottom: 0.55rem;
    }
    .is-author-name {
        font-weight: 600;
        color: #0F172A;
        font-size: 0.96rem;
    }
    .is-meta {
        font-size: 0.8rem;
        color: #64748B;
    }
    .is-post-body {
        color: #1E293B;
        font-size: 0.95rem;
        line-height: 1.55;
        white-space: pre-wrap;
        word-break: break-word;
        margin-top: 0.35rem;
    }

    /* Category Badges (text-only, no emojis) */
    .is-badge {
        display: inline-block;
        font-size: 0.72rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        padding: 0.18rem 0.55rem;
        border-radius: 6px;
        border: 1px solid transparent;
    }
    .is-badge-announcement {
        background: #FEF2F2;
        color: #991B1B;
        border-color: #FECACA;
    }
    .is-badge-engineering {
        background: #EFF6FF;
        color: #1E40AF;
        border-color: #BFDBFE;
    }
    .is-badge-operations {
        background: #FFFBEB;
        color: #92400E;
        border-color: #FDE68A;
    }
    .is-badge-general {
        background: #F1F5F9;
        color: #334155;
        border-color: #CBD5E1;
    }

    /* E2EE banner & chat bubbles */
    .is-e2ee-banner {
        background: linear-gradient(105deg,#ECFDF5,#EFF6FF);
        border: 1px solid #A7F3D0;
        border-left: 4px solid #10B981;
        color: #166534;
        border-radius: 13px;
        padding: 0.8rem 1rem;
        font-size: 0.84rem;
        font-weight: 550;
        margin-bottom: 0.95rem;
    }
    .is-msg-row {
        display: flex;
        flex-direction: column;
        margin-bottom: 0.65rem;
    }
    .is-msg-row-out {
        align-items: flex-end;
    }
    .is-msg-row-in {
        align-items: flex-start;
    }
    .is-msg-bubble {
        max-width: 82%;
        padding: 0.65rem 0.9rem;
        border-radius: 10px;
        font-size: 0.92rem;
        line-height: 1.45;
        word-break: break-word;
        white-space: pre-wrap;
    }
    .is-msg-out {
        background: linear-gradient(135deg,#4F46E5,#9333EA);
        color: #FFFFFF;
        border-bottom-right-radius: 3px;
        box-shadow: 0 5px 12px rgba(79,70,229,.18);
    }
    .is-msg-in {
        background: linear-gradient(135deg,#FFFFFF,#F5F3FF);
        color: #0F172A;
        border: 1px solid #DDD6FE;
        border-bottom-left-radius: 3px;
    }
    .is-msg-time {
        font-size: 0.72rem;
        color: #64748B;
        margin-top: 0.2rem;
    }

    /* Fingerprint monospace box */
    .is-fingerprint {
        font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
        font-size: 0.8rem;
        background: #F8FAFC;
        border: 1px solid #CBD5E1;
        border-radius: 6px;
        padding: 0.45rem 0.7rem;
        color: #0F172A;
        word-break: break-all;
    }

    /* Prominent, easy-to-tap LAN link for phones */
    .is-link-card {
        border-radius: 14px;
        padding: 1.15rem;
        background: linear-gradient(145deg, #FFFFFF 0%, #F4F8FF 100%);
    }
    .is-link-card-title {
        color: #0F172A;
        font-size: 1.02rem;
        font-weight: 700;
        margin-bottom: 0.25rem;
    }
    .is-mobile-link {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 0.75rem;
        min-height: 48px;
        margin: 0.8rem 0 0.45rem;
        padding: 0.7rem 0.95rem;
        border-radius: 10px;
        background: #1D4ED8;
        color: #FFFFFF !important;
        font-size: 0.96rem;
        font-weight: 650;
        text-decoration: none !important;
        box-shadow: 0 4px 10px rgba(29, 78, 216, 0.18);
        transition: background 120ms ease, transform 120ms ease;
    }
    .is-mobile-link:hover {
        background: #1E40AF;
        color: #FFFFFF !important;
        transform: translateY(-1px);
    }
    .is-url-text {
        color: #475569;
        font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
        font-size: 0.82rem;
        overflow-wrap: anywhere;
        padding: 0.2rem 0 0.6rem;
    }
    .is-link-extra {
        overflow-wrap: anywhere;
        padding-top: 0.25rem;
    }
    .is-link-extra a {
        color: #1D4ED8;
    }

    /* Touch-friendly buttons */
    .stButton > button,
    [data-testid="stButton"] button,
    [data-testid="stFormSubmitButton"] button {
        min-height: 44px;
        border: 1px solid #D8DEFF;
        border-radius: 12px;
        background: linear-gradient(135deg,#F5F3FF,#EEF2FF);
        color: #4338CA;
        font-weight: 700;
        transition: transform 120ms ease, box-shadow 120ms ease;
    }
    .stButton > button[kind="primary"],
    [data-testid="stButton"] button[kind="primary"],
    [data-testid="stFormSubmitButton"] button[kind="primary"],
    [data-testid="stBaseButton-primary"] {
        border: 0;
        background: linear-gradient(110deg, #4F46E5, #7C3AED);
        color: white;
        box-shadow: 0 4px 12px rgba(79, 70, 229, 0.2);
    }
    .stButton > button:hover, [data-testid="stButton"] button:hover,
    [data-testid="stFormSubmitButton"] button:hover {
        transform: translateY(-1px);
        box-shadow: 0 5px 14px rgba(49, 46, 129, 0.16);
    }
    [data-testid="stTabs"] [role="tablist"] {
        gap: 0.35rem;
        padding: 0.3rem;
        border-radius: 13px;
        background: #EEF2FF;
    }
    [data-testid="stTabs"] button[role="tab"] {
        min-height: 42px;
        border-radius: 10px;
        font-weight: 650;
    }
    [data-testid="stTabs"] button[aria-selected="true"] {
        background: white;
        box-shadow: 0 2px 8px rgba(49, 46, 129, 0.10);
        color: #4338CA;
    }
    [data-testid="stTextInput"] input,
    [data-testid="stTextArea"] textarea,
    [data-testid="stSelectbox"] [data-baseweb="select"] > div {
        border-radius: 11px;
        border-color: #D8DEEA;
        background-color: #FFFFFF;
    }
    [data-testid="stTextInput"] input:focus,
    [data-testid="stTextArea"] textarea:focus {
        border-color: #818CF8;
        box-shadow: 0 0 0 2px rgba(99, 102, 241, 0.12);
    }
    h1, h2, h3 { color: #1E1B4B !important; letter-spacing: -0.025em; }
    [data-testid="stMetric"] {
        padding: 0.8rem 0.9rem;
        border: 1px solid #E3E7F2;
        border-radius: 14px;
        background: linear-gradient(145deg, white, #F5F7FF);
        box-shadow: 0 3px 12px rgba(30, 41, 90, 0.045);
    }
    [data-testid="stMetricValue"] { color: #4338CA; }
    [data-testid="stExpander"] {
        border: 1px solid #E1E6F1;
        border-radius: 15px;
        background: rgba(255,255,255,0.88);
        overflow: hidden;
    }
    [data-testid="stExpander"] summary { font-weight: 650; color: #312E81; }
    [data-testid="stExpander"] summary:hover { color:#6D28D9; }
    [data-testid="stSelectbox"] [data-baseweb="select"] > div:focus-within { border-color:#818CF8; box-shadow:0 0 0 2px rgba(99,102,241,.12); }
    [data-testid="stAlert"] { border-radius: 12px; }
    hr { border-color: #E3E7F0 !important; }
    .is-user-chip {
        background: #EDE9FE;
        border-color: #DDD6FE;
        color: #5B21B6;
    }

    /* Mobile breakpoints */
    @media (max-width: 640px) {
        .block-container {
            padding-left: 0.75rem !important;
            padding-right: 0.75rem !important;
            padding-top: 0.8rem !important;
        }
        .is-header {
            padding: 0.9rem;
            border-radius: 15px;
        }
        .is-card {
            padding: 0.85rem 0.9rem;
        }
        .is-msg-bubble {
            max-width: 92%;
        }
        .is-link-card {
            padding: 0.9rem;
        }
        .is-mobile-link {
            min-height: 50px;
            font-size: 0.94rem;
        }
        .is-brand-title { font-size: 1.3rem; }
        .is-brand-sub { font-size: 0.76rem; }
        [data-testid="stMetric"] { padding: 0.65rem; }
        .is-welcome-hero { min-height:0; padding:1.25rem 1.1rem; border-radius:19px; }
        .is-hero-art { position:absolute; right:-60px; bottom:-45px; width:145px; height:155px; margin:0; opacity:0.25; transform:scale(0.88); }
        .is-art-card { transform:scale(0.84) rotate(8deg); transform-origin:top left; }
        .is-art-card-front { transform:scale(0.84) rotate(-5deg); }
        .is-hero-content { max-width:100%; }
        .is-hero-kicker { margin-top:1rem; }
        .is-hero-copy { max-width:92%; font-size:0.91rem; }
        .is-brand-footer { margin-top:1.5rem; font-size:0.73rem; }
        .is-quote-strip { padding:0.68rem 0.75rem; }
        .is-quote-strip strong { font-size:0.8rem; }
        .is-quote-strip small { max-width:240px; font-size:0.68rem; }
        .is-section-banner { padding:0.85rem; border-radius:14px; }
        .is-section-mark { flex-basis:37px; height:37px; border-radius:12px; }
        .is-section-title { font-size:1.08rem; }
        .is-section-copy { max-width:80%; font-size:0.72rem; }
        .is-section-deco { right:0.6rem; font-size:2.1rem; }
    }
</style>
"""
