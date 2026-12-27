import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
import streamlit as st

APP_NAME = "COURTLINE"
DB_PATH = Path(__file__).with_name("courtline.db")
STARTING_BANKROLL = 1000.00

# Fictional sample markets for software testing only — not live events or odds.
GAMES = [
    {"id":"nba-1","league":"NBA","sport":"Basketball","away":"Phoenix Suns","home":"Los Angeles Lakers",
     "markets":[("Moneyline",[("Phoenix Suns",1.85),("Los Angeles Lakers",1.95)]),("Spread",[("Phoenix Suns +3.5",1.91),("Los Angeles Lakers -3.5",1.91)]),("Total Points",[("Over 224.5",1.91),("Under 224.5",1.91)])]},
    {"id":"nba-2","league":"NBA","sport":"Basketball","away":"Boston Celtics","home":"Golden State Warriors",
     "markets":[("Moneyline",[("Boston Celtics",1.72),("Golden State Warriors",2.15)]),("Spread",[("Boston Celtics -4.5",1.91),("Golden State Warriors +4.5",1.91)]),("Total Points",[("Over 229.5",1.91),("Under 229.5",1.91)])]},
    {"id":"nfl-1","league":"NFL","sport":"Football","away":"Kansas City Chiefs","home":"Buffalo Bills",
     "markets":[("Moneyline",[("Kansas City Chiefs",1.90),("Buffalo Bills",1.90)]),("Spread",[("Chiefs +2.5",1.91),("Bills -2.5",1.91)]),("Total Points",[("Over 47.5",1.91),("Under 47.5",1.91)])]},
    {"id":"mlb-1","league":"MLB","sport":"Baseball","away":"Los Angeles Dodgers","home":"Arizona Diamondbacks",
     "markets":[("Moneyline",[("Los Angeles Dodgers",1.75),("Arizona Diamondbacks",2.10)]),("Run Line",[("Dodgers -1.5",2.05),("Diamondbacks +1.5",1.78)]),("Total Runs",[("Over 8.5",1.91),("Under 8.5",1.91)])]},
    {"id":"nhl-1","league":"NHL","sport":"Hockey","away":"Edmonton Oilers","home":"Vegas Golden Knights",
     "markets":[("Moneyline",[("Edmonton Oilers",1.95),("Vegas Golden Knights",1.85)]),("Puck Line",[("Oilers -1.5",2.20),("Golden Knights +1.5",1.70)]),("Total Goals",[("Over 6.0",1.91),("Under 6.0",1.91)])]},
    {"id":"nhl-2","league":"NHL","sport":"Hockey","away":"Toronto Maple Leafs","home":"Montreal Canadiens",
     "markets":[("Moneyline",[("Toronto Maple Leafs",1.70),("Montreal Canadiens",2.20)]),("Puck Line",[("Maple Leafs -1.5",2.05),("Canadiens +1.5",1.78)]),("Total Goals",[("Over 6.5",1.95),("Under 6.5",1.85)])]},
]

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def connect():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.execute("PRAGMA foreign_keys=ON")
    return con

def init_db():
    with connect() as con:
        con.execute("CREATE TABLE IF NOT EXISTS account(id INTEGER PRIMARY KEY CHECK(id=1), balance_cents INTEGER NOT NULL)")
        con.execute("INSERT OR IGNORE INTO account VALUES(1, ?)", (int(STARTING_BANKROLL*100),))
        con.execute("""CREATE TABLE IF NOT EXISTS tickets(
            id INTEGER PRIMARY KEY AUTOINCREMENT, placed_at TEXT NOT NULL, bet_type TEXT NOT NULL,
            selections TEXT NOT NULL, odds REAL NOT NULL, stake_cents INTEGER NOT NULL,
            payout_cents INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'Open', settled_at TEXT)""")
        con.execute("""CREATE TABLE IF NOT EXISTS ledger(
            id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,
            entry_type TEXT NOT NULL, amount_cents INTEGER NOT NULL, note TEXT NOT NULL)""")
        if con.execute("SELECT COUNT(*) FROM ledger").fetchone()[0] == 0:
            con.execute("INSERT INTO ledger(created_at,entry_type,amount_cents,note) VALUES(?,?,?,?)",
                        (now(),"Demo starting balance",100000,"Virtual bankroll initialized"))

def balance():
    with connect() as con:
        return con.execute("SELECT balance_cents FROM account WHERE id=1").fetchone()[0]

def get_tickets():
    with connect() as con:
        return con.execute("SELECT id,placed_at,bet_type,selections,odds,stake_cents,payout_cents,status FROM tickets ORDER BY id DESC").fetchall()

def place_ticket(picks, stake):
    stake_cents = int(round(stake*100))
    combined = 1.0
    for p in picks:
        combined *= p["odds"]
    payout = int(round(stake_cents*combined))
    timestamp = now()
    with connect() as con:
        cur = con.execute("UPDATE account SET balance_cents=balance_cents-? WHERE id=1 AND balance_cents>=?",
                          (stake_cents,stake_cents))
        if cur.rowcount != 1:
            return False, "Not enough virtual funds. Refresh your balance."
        kind = "Single" if len(picks)==1 else "Parlay"
        con.execute("INSERT INTO tickets(placed_at,bet_type,selections,odds,stake_cents,payout_cents) VALUES(?,?,?,?,?,?)",
                    (timestamp,kind,json.dumps(picks),combined,stake_cents,payout))
        con.execute("INSERT INTO ledger(created_at,entry_type,amount_cents,note) VALUES(?,?,?,?)",
                    (timestamp,"Paper stake",-stake_cents,f"{kind} ticket"))
    return True, f"Paper ticket placed. Potential return: ${payout/100:,.2f}"

def settle(ticket_id, outcome):
    with connect() as con:
        row = con.execute("SELECT stake_cents,payout_cents,status FROM tickets WHERE id=?",(ticket_id,)).fetchone()
        if not row or row[2] != "Open":
            return False
        stake,payout,_ = row
        credit = payout if outcome=="Won" else stake if outcome=="Void" else 0
        timestamp = now()
        if credit:
            con.execute("UPDATE account SET balance_cents=balance_cents+? WHERE id=1",(credit,))
            con.execute("INSERT INTO ledger(created_at,entry_type,amount_cents,note) VALUES(?,?,?,?)",
                        (timestamp,f"Paper ticket {outcome.lower()}",credit,f"Ticket #{ticket_id}"))
        con.execute("UPDATE tickets SET status=?,settled_at=? WHERE id=? AND status='Open'",
                    (outcome,timestamp,ticket_id))
    return True

def pretty_time(value):
    try:
        return datetime.fromisoformat(value).astimezone().strftime("%b %d, %Y · %I:%M %p")
    except Exception:
        return value

st.set_page_config(page_title=f"{APP_NAME} Sportsbook Demo",page_icon="🏟️",layout="wide")
init_db()
if "slip" not in st.session_state:
    st.session_state.slip = []

st.markdown("""<style>
.stApp{background:#090d18;color:#f3f5fa}
[data-testid="stMetric"]{background:#121b2c;border:1px solid #26364f;padding:15px;border-radius:13px}
.notice{background:#332817;border:1px solid #80602b;color:#ffe5b1;padding:12px 14px;border-radius:10px;margin:8px 0 18px}
</style>""",unsafe_allow_html=True)
st.caption("YOUR INDEPENDENT SPORTSBOOK CONCEPT")
st.title(f"🏟️ {APP_NAME}")
st.caption("Version 2 · NBA · NFL · MLB · NHL · Virtual-money prototype")
st.markdown('<div class="notice"><b>DEMO MODE:</b> Matchups and odds are fictional illustrative placeholders, not live schedules or prices. No real-money wagering or payments.</div>',unsafe_allow_html=True)

tickets = get_tickets()
open_count = sum(t[7]=="Open" for t in tickets)
m1,m2,m3,m4 = st.columns(4)
m1.metric("Virtual balance",f"${balance()/100:,.2f}")
m2.metric("Open tickets",open_count)
m3.metric("Settled tickets",len(tickets)-open_count)
m4.metric("Slip selections",len(st.session_state.slip))

games_tab,slip_tab,history_tab,ledger_tab = st.tabs(["🏟️ Sports & markets","🎟️ Bet slip","📈 Ticket history","🧾 Balance ledger"])
with games_tab:
    league = st.radio("League",["All","NBA","NFL","MLB","NHL"],horizontal=True)
    for game in [g for g in GAMES if league=="All" or g["league"]==league]:
        with st.container(border=True):
            left,right = st.columns([4,1])
            left.caption(f"{game['league']} · {game['sport']} · Demo event")
            left.subheader(f"{game['away']} vs. {game['home']}")
            right.caption("ILLUSTRATIVE ODDS")
            market_cols = st.columns(3)
            for col,(market,options) in zip(market_cols,game["markets"]):
                with col:
                    st.markdown(f"**{market}**")
                    for label,odds in options:
                        sid=f"{game['id']}|{market}|{label}"
                        exists=any(p["sid"]==sid for p in st.session_state.slip)
                        if st.button(f"{label} · {odds:.2f}",key=f"pick_{sid}",disabled=exists,use_container_width=True):
                            st.session_state.slip.append({"sid":sid,"game_id":game["id"],"league":game["league"],
                                "matchup":f"{game['away']} vs. {game['home']}","market":market,"pick":label,"odds":odds})
                            st.rerun()

with slip_tab:
    st.subheader("Your paper bet slip")
    if not st.session_state.slip:
        st.info("Add a selection from Sports & markets to start.")
    else:
        for i,p in enumerate(st.session_state.slip):
            a,b=st.columns([5,1])
            a.markdown(f"**{p['matchup']}**")
            a.caption(f"{p['league']} · {p['market']} · {p['pick']} · {p['odds']:.2f}")
            if b.button("Remove",key=f"remove_{p['sid']}"):
                st.session_state.slip.pop(i); st.rerun()
        game_ids=[p["game_id"] for p in st.session_state.slip]
        same_game=len(game_ids)!=len(set(game_ids))
        if same_game:
            st.warning("Only one selection per game is allowed in a parlay demo. Remove duplicate-game selections.")
        combined=1.0
        for p in st.session_state.slip: combined*=p["odds"]
        st.caption("Single" if len(st.session_state.slip)==1 else f"Parlay · {len(st.session_state.slip)} legs")
        st.metric("Combined decimal odds",f"{combined:.2f}")
        available=balance()/100
        stake=st.number_input("Virtual stake ($)",min_value=1.0,max_value=max(1.0,available),
                              value=min(10.0,max(1.0,available)),step=1.0)
        st.metric("Potential return (includes stake)",f"${stake*combined:,.2f}")
        st.caption(f"Potential profit: ${stake*(combined-1):,.2f}")
        if st.button("Place paper ticket",type="primary",use_container_width=True,disabled=same_game or stake>available):
            ok,msg=place_ticket(st.session_state.slip,stake)
            if ok:
                st.session_state.slip=[]; st.success(msg); st.rerun()
            else: st.error(msg)
        if st.button("Clear slip"):
            st.session_state.slip=[]; st.rerun()

with history_tab:
    st.subheader("Ticket history")
    if not tickets: st.info("No paper tickets yet.")
    for tid,placed,kind,raw,odds,stake,payout,status in tickets:
        picks=json.loads(raw)
        with st.container(border=True):
            l,r=st.columns([4,1])
            l.markdown(f"**Ticket #{tid} · {kind} · {status}**")
            l.caption(f"Placed {pretty_time(placed)} · Combined odds {odds:.2f}")
            for p in picks: l.write(f"• {p['league']} | {p['matchup']} | {p['market']}: {p['pick']} @ {p['odds']:.2f}")
            l.write(f"Stake: **${stake/100:,.2f}** · Potential return: **${payout/100:,.2f}**")
            if status=="Open":
                outcome=r.selectbox("Demo outcome",["Won","Lost","Void"],key=f"outcome_{tid}")
                if r.button("Settle demo",key=f"settle_{tid}"):
                    if settle(tid,outcome): st.success("Ticket settled."); st.rerun()
                    else: st.error("Ticket was already settled.")
    st.caption("Manual settlement is only for testing. It does not use official sports results.")

with ledger_tab:
    st.subheader("Virtual balance activity")
    with connect() as con:
        rows=con.execute("SELECT created_at,entry_type,amount_cents,note FROM ledger ORDER BY id DESC LIMIT 100").fetchall()
    for created,kind,amount,note in rows:
        sign="+" if amount>=0 else "−"
        st.write(f"**{sign}${abs(amount)/100:,.2f}** · {kind} — {note}")
        st.caption(pretty_time(created))

st.divider()
st.caption("COURTLINE is a software prototype, not a licensed sportsbook. No real-money deposits, withdrawals, payments, or wagering.")
