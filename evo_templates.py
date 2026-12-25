"""Ready-made starting points. Each one is only a set of pages and boxes:
organisers can rename, delete or add anything afterwards."""
from evo_core import OpError, default_theme, make_block, new_doc, new_id

N, T, C, CH, D, TM, R, L = "number", "text", "choice", "check", "date", "time", "rating", "link"


def page(name, *blocks):
    return {"id": new_id("p"), "name": name, "blocks": list(blocks)}


def board(title, table, width=1, top=10, order="desc", score=None):
    b = make_block("leaderboard", title, width)
    b["source"] = table["id"]
    b["nameCol"] = table["columns"][0]["id"]
    nums = [c for c in table["columns"] if c["type"] in ("number", "total")]
    pick = next((c for c in nums if c["name"] == score), nums[-1] if nums else None)
    b["scoreCol"] = pick["id"] if pick else ""
    b["top"], b["order"] = top, order
    return b


def stat(title, table, agg="count", col=None, prefix="", suffix=""):
    b = make_block("stat", title)
    b["source"], b["agg"], b["prefix"], b["suffix"] = table["id"], agg, prefix, suffix
    if col:
        b["col"] = next(c["id"] for c in table["columns"] if c["name"] == col)
    return b


def timer(title, minutes, mode="countdown"):
    b = make_block("timer", title)
    b["mode"], b["duration"] = mode, int(minutes * 60)
    return b


def counter(title, label, step=1, goal=None):
    b = make_block("counter", title, label=label)
    b["step"], b["goal"] = step, goal
    return b


def tbl(title, cols, rows=(), width=3):
    return make_block("table", title, width, columns=cols, rows=list(rows))


# ---------------------------------------------------------------- templates
def blank():
    t = tbl("Participants", [("Name", T), ("Team / College", T), ("Phone", T), ("Checked in", CH)])
    return "My event", "", "midnight", [page("Overview",
        make_block("announce", "Welcome", 3, text="Welcome! Click Edit layout to build your event."),
        stat("Participants", t), counter("At the venue", "people"), timer("Next round", 10), t)]


def competition():
    scores = tbl("Scoreboard", [("Team", T), ("College", T), ("Round 1", N), ("Round 2", N), ("Round 3", N),
                                {"name": "Total", "type": "total"}],
                 [("Team Alpha", "North College", 12, 15, 9), ("Team Beta", "South College", 10, 18, 14),
                  ("Team Gamma", "East College", 14, 11, 16)])
    reg = tbl("Registrations", [("Team", T), ("Captain", T), ("Phone", T), ("Members", N),
                                {"name": "Paid", "type": "check"}, {"name": "Status", "type": "choice",
                                                                     "options": ["Registered", "Checked in", "Out"]}],
              [("Team Alpha", "Asha", "", 4, True, "Checked in")])
    sched = tbl("Schedule", [("Time", TM), ("Round", T), ("Venue", T), ("Judge", T),
                             {"name": "Status", "type": "choice", "options": ["Upcoming", "Live", "Done"]}],
                [("10:00", "Round 1: Prelims", "Hall A", "", "Upcoming"),
                 ("12:00", "Round 2: Semis", "Hall A", "", "Upcoming"),
                 ("15:00", "Round 3: Final", "Main stage", "", "Upcoming")])
    return "Grand Competition", "May the best team win", "arena", [
        page("Live", make_block("announce", "Now", 3, text="Round 1 is live in Hall A"),
             board("Leaderboard", scores, 2), timer("Round timer", 15), scores),
        page("Teams", stat("Teams registered", reg), stat("Teams paid", reg, "checked", "Paid"), reg),
        page("Schedule", sched, make_block("notes", "Rules", 3, text="1. Each round is scored out of 20.\n2. Judges' decision is final.\n3. Report 15 minutes before your slot.")),
    ]


def college_fest():
    events = tbl("Events", [("Event", T), ("Category", C, ["Cultural", "Technical", "Sports", "Literary", "Fun"]),
                            ("Date", D), ("Time", TM), ("Venue", T), ("Coordinator", T), ("Phone", T),
                            {"name": "Status", "type": "choice", "options": ["Planned", "Ready", "Live", "Done"]}],
                 [("Battle of Bands", "Cultural", "", "18:00", "Open air theatre", "", "", "Planned"),
                  ("Code Sprint", "Technical", "", "10:00", "Lab 3", "", "", "Planned"),
                  ("Treasure Hunt", "Fun", "", "14:00", "Campus", "", "", "Planned")])
    vol = tbl("Volunteers", [("Name", T), ("Team", C, ["Registration", "Stage", "Hospitality", "Security", "Media"]),
                             ("Phone", T), ("Shift", T), ("On duty", CH)])
    budget = tbl("Budget", [("Item", T), ("Category", C, ["Venue", "Sound", "Food", "Prizes", "Printing", "Other"]),
                            ("Budget", N), ("Spent", N), ("Paid by", T), ("Receipt", CH)],
                 [("Stage and lights", "Sound", 40000, 0, "", False), ("Prizes", "Prizes", 25000, 0, "", False)])
    sponsors = tbl("Sponsors", [("Sponsor", T), ("Tier", C, ["Title", "Gold", "Silver", "Partner"]),
                                ("Amount", N), ("Contact", T), ("Received", CH)])
    return "College Fest", "Three days of culture, tech and fun", "festival", [
        page("Dashboard", make_block("announce", "Welcome", 3, text="Welcome to the fest!"),
             stat("Events", events), stat("Volunteers on duty", vol, "checked", "On duty"),
             stat("Spent so far", budget, "sum", "Spent"), events),
        page("Volunteers", counter("Footfall", "visitors"), vol),
        page("Money", stat("Total budget", budget, "sum", "Budget"), stat("Spent", budget, "sum", "Spent"),
             stat("Sponsorship", sponsors, "sum", "Amount"), budget, sponsors),
        page("Tasks", make_block("checklist", "Before the fest", 2, items=[
            "Book venue", "Confirm sound vendor", "Print passes", "Brief volunteers", "Prize money in envelopes"]),
             make_block("link", "Links", 1, items=[("Registration form", "https://forms.google.com"),
                                                   ("Campus map", "https://maps.google.com")])),
    ]


def hackathon():
    teams = tbl("Teams", [("Team", T), ("Project", T), ("Track", C, ["AI", "Fintech", "Health", "Open"]),
                          ("Members", N), ("Table no.", N), ("Submitted", CH)])
    judging = tbl("Judging", [("Team", T), ("Idea", N), ("Execution", N), ("Design", N), ("Pitch", N),
                              {"name": "Total", "type": "total"}])
    return "Hackathon", "24 hours to build something great", "terminal", [
        page("Live", timer("Hacking ends in", 24 * 60), stat("Teams", teams),
             stat("Submitted", teams, "checked", "Submitted"), board("Top teams", judging, 3), teams),
        page("Judging", judging, make_block("notes", "Judging guide", 3,
             text="Score each criterion from 0 to 10. Total is added automatically.")),
        page("Help desk", make_block("checklist", "Mentor requests", 2, items=[]),
             make_block("link", "Resources", 1, items=[("Submission form", "https://forms.google.com")])),
    ]


def sports():
    teams = tbl("Points table", [("Team", T), ("Played", N), ("Won", N), ("Drawn", N), ("Lost", N),
                                 ("Points", N), ("Goal diff", N)],
                [("Tigers", 0, 0, 0, 0, 0, 0), ("Eagles", 0, 0, 0, 0, 0, 0), ("Sharks", 0, 0, 0, 0, 0, 0),
                 ("Wolves", 0, 0, 0, 0, 0, 0)])
    fixtures = tbl("Fixtures", [("Time", TM), ("Home", T), ("Away", T), ("Ground", T), ("Score", T),
                                {"name": "Status", "type": "choice", "options": ["Upcoming", "Live", "Full time"]}],
                   [("09:00", "Tigers", "Eagles", "Ground 1", "", "Upcoming"),
                    ("09:00", "Sharks", "Wolves", "Ground 2", "", "Upcoming")])
    return "Sports Meet", "Play hard, play fair", "arena", [
        page("Live", make_block("announce", "Now playing", 3, text="Tigers vs Eagles on Ground 1"),
             board("Standings", teams, 2, score="Points"), timer("Match clock", 0, "stopwatch"), fixtures),
        page("Table", teams),
    ]


def quiz():
    scores = tbl("Scores", [("Team", T), ("R1", N), ("R2", N), ("R3", N), ("R4", N), ("Buzzer", N),
                            {"name": "Total", "type": "total"}],
                 [("Quizzards", 0, 0, 0, 0, 0), ("Know-it-alls", 0, 0, 0, 0, 0)])
    return "Quiz Night", "Fastest fingers first", "neon", [
        page("Scoreboard", board("Leaderboard", scores, 2), timer("Answer time", 1), scores),
        page("Host", make_block("checklist", "Rounds", 2, items=["General", "Science", "Sports", "Rapid fire", "Buzzer"]),
             make_block("notes", "Host notes", 1, text="Tie-breaker: closest guess wins.")),
    ]


def trade_fair():
    traders = tbl("Traders", [("Trader / Team", T), ("Tokens", N), ("Iron", N), ("Spices", N), ("Salt", N),
                              ("Timber", N), {"name": "Goods total", "type": "total", "sources": ["Iron", "Spices", "Salt", "Timber"]}],
                  [("Team 1", 100, 2, 2, 2, 2), ("Team 2", 100, 2, 2, 2, 2)])
    trades = tbl("Trades", [("Time", TM), ("From", T), ("To", T), ("Gave", T), ("Got", T), ("Approved", CH)])
    return "Barter Market", "Trade smart, end rich", "gala", [
        page("Market", board("Richest traders", traders, 2, score="Tokens"), counter("Trades made", "trades"),
             timer("Market closes in", 45), traders),
        page("Trade log", trades),
    ]


def conference():
    talks = tbl("Agenda", [("Time", TM), ("Session", T), ("Speaker", T), ("Room", T),
                           {"name": "Status", "type": "choice", "options": ["Upcoming", "Live", "Done"]}],
                [("09:30", "Opening keynote", "", "Auditorium", "Upcoming"), ("11:00", "Panel discussion", "", "Hall 2", "Upcoming")])
    guests = tbl("Attendees", [("Name", T), ("Organisation", T), ("Email", T),
                               ("Ticket", C, ["Student", "General", "VIP", "Speaker"]), ("Checked in", CH)])
    return "Conference", "Ideas worth sharing", "paper", [
        page("Today", make_block("announce", "Now", 3, text="Opening keynote at 09:30 in the Auditorium"), talks),
        page("Check-in", stat("Registered", guests), stat("Checked in", guests, "checked", "Checked in"),
             counter("Walk-ins", "people"), guests),
        page("Feedback", tbl("Feedback", [("Session", T), ("Rating", R), ("Comment", T)])),
    ]


def cultural_night():
    acts = tbl("Run of show", [("Slot", TM), ("Act", T), ("Performers", T), ("Duration (min)", N),
                               ("Mic / props", T), ("Ready backstage", CH)],
               [("19:00", "Welcome dance", "", 6, "", False), ("19:10", "Band", "", 12, "3 mics", False)])
    judges = tbl("Judges' scores", [("Act", T), ("Judge 1", N), ("Judge 2", N), ("Judge 3", N),
                                    {"name": "Total", "type": "total"}])
    return "Cultural Night", "Lights, music, magic", "sunset", [
        page("Stage", make_block("announce", "On stage", 3, text="Up next: Welcome dance"),
             timer("Act timer", 6), stat("Acts ready", acts, "checked", "Ready backstage"), acts),
        page("Judging", board("Best act", judges, 1), judges),
    ]


TEMPLATES = {
    "blank": ("Blank", "Start almost empty and build your own", blank),
    "competition": ("Competition", "Teams, rounds, live leaderboard, schedule", competition),
    "college_fest": ("College fest", "Events, volunteers, budget, sponsors, tasks", college_fest),
    "hackathon": ("Hackathon", "Teams, submissions, judging totals, countdown", hackathon),
    "sports": ("Sports meet", "Points table, fixtures, match clock", sports),
    "quiz": ("Quiz night", "Round scores, buzzer points, answer timer", quiz),
    "trade_fair": ("Trade / barter fair", "Traders' tokens and goods, trade log", trade_fair),
    "conference": ("Conference / seminar", "Agenda, check-in, feedback ratings", conference),
    "cultural_night": ("Cultural night", "Run of show, backstage checks, judges", cultural_night),
}


def listing():
    return [{"id": k, "name": v[0], "about": v[1]} for k, v in TEMPLATES.items()]


def build(key, keep_theme=None):
    if key not in TEMPLATES:
        raise OpError("Unknown template.")
    name, tagline, preset, pages = TEMPLATES[key][2]()
    doc = new_doc(name)
    doc["event"]["tagline"] = tagline
    doc["event"]["theme"] = keep_theme or default_theme(preset)
    doc["pages"] = pages
    return doc
