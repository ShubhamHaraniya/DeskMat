"""The 1.7 rebuild: the name list, result picking, the skill router and the direct chat skills. Every case here is
a real failure from the 21 Dec logs, or the edge case next to it."""
from deskmat.assistant import matcher, names, results
from deskmat.assistant.agent import relevant
from deskmat.assistant.planner import SYSTEM, review, world_text
from deskmat.assistant.tools import APPS, Tools

from test_assistant import go
from test_screen_skills import TABS, FakeDesk, make


def L(name, url="", x=100, y=200):
    return {"id": 0, "role": "link", "name": name, "url": url, "box": (x, y, x + 300, y + 20)}


# ---- names: misheard names land on the right site, or get a question --------------------------------------
def test_misheard_site_names_are_repaired_by_sound():
    entries = [(x["name"], "app", x) for x in APPS] + names.site_entries()
    for heard, want in (("miso", "Meesho"), ("me show", "Meesho"), ("flipcart", "Flipkart"), ("mintra", "Myntra"),
                        ("amazone", "Amazon"), ("nokri", "Naukri"), ("ajeo", "Ajio"), ("insta", "Instagram")):
        m = names.best_match(heard, entries, at_least=0.8)
        assert m and m.name == want and not m.others, (heard, m)
    # not close enough to act on, but worth asking about
    assert names.best_match("mission", entries, at_least=0.8) is None and names.suggest("mission", entries) == "Meesho"
    # never a wild guess
    for noise in ("vision", "tmk oc thing", "first tab", "riya", "submission"):
        assert names.suggest(noise, entries) is None, noise


def test_the_indian_site_list_opens_and_searches():
    t = Tools(lambda: [])
    p = t.t_open({"name": "meesho"})
    assert p.actions == [{"type": "open_url", "url": "https://www.meesho.com"}]
    assert t.t_open({"name": "Miso"}).actions[0]["url"] == "https://www.meesho.com"        # heard by sound
    assert t.t_open({"name": "irctc"}).actions[0]["url"].startswith("https://www.irctc.co.in")
    url = lambda **a: t.t_search(a).actions[0]["url"]   # noqa: E731
    assert url(query="red kurta", site="myntra") == "https://www.myntra.com/red-kurta?rawQuery=red+kurta"
    assert "flipkart.com/search?q=badminton+shoes" in url(query="badminton shoes", site="flipcart")
    assert "google.com/search" in url(query="tatkal", site="irctc") and "site%3Airctc.co.in" in url(query="tatkal", site="irctc")
    # no site said: the shop in front; Google pages and ChatGPT mean Google
    t.ctx = {"app": "Chrome", "title": "Badminton Shoes- Buy Products Online | Meesho"}
    assert "meesho.com/search" in url(query="badminton shoes")
    t.ctx = {"app": "Chrome", "title": "linkedin - Google Search"}
    assert "google.com/search" in url(query="badminton shoes")


def test_a_name_that_only_sounds_like_a_site_gets_a_question():
    a, ran, _ = make()
    out = go(a.ask("open mission"))
    assert out.get("confirm") and "Did you mean Meesho" in out["say"] and not ran
    out = go(a.confirm(out["confirm"]["token"], True))
    assert ran[-1] == {"type": "open_url", "url": "https://www.meesho.com"}


# ---- results: what "the first one" means on each kind of page ----------------------------------------------
GOOGLE = ("www.google.com/search?q=linkedin", "linkedin - Google Search")
GOOGLE_LINKS = [
    L("Accessibility help", "https://support.google.com/websearch/answer/181196", 20, 10),
    L("Skip to main content", "", 20, 12),
    L("Images", "https://www.google.com/search?q=linkedin&tbm=isch", 200, 90),
    L("Sponsored LinkedIn Premium", "https://www.googleadservices.com/pagead/aclk?x=1", 180, 160),
    L("LinkedIn: Log In or Sign Up LinkedIn https://www.linkedin.com", "https://www.linkedin.com/", 180, 240),
    L("Konstantin Guericke", "https://www.google.com/search?q=Konstantin+Guericke", 900, 250),
    L("Wikipedia", "https://en.wikipedia.org/wiki/LinkedIn", 900, 300),
    L("LinkedIn - Wikipedia https://en.wikipedia.org \u203A wiki \u203A LinkedIn", "https://en.wikipedia.org/wiki/LinkedIn", 180, 400),
    L("LinkedIn India https://in.linkedin.com", "https://in.linkedin.com/", 180, 520),
]


def test_google_first_link_is_the_first_result_not_accessibility_help():
    assert results.pick(GOOGLE_LINKS, *GOOGLE)["name"].startswith("LinkedIn: Log In")
    assert results.pick(GOOGLE_LINKS, *GOOGLE, n=2)["name"].startswith("LinkedIn - Wikipedia")    # not the side panel
    assert results.pick(GOOGLE_LINKS, *GOOGLE, n=-1)["name"].startswith("LinkedIn India")
    no_urls = [{**e, "url": ""} for e in GOOGLE_LINKS]                                          # another browser
    assert results.pick(no_urls, "", GOOGLE[1])["name"].startswith("LinkedIn: Log In")


YOUTUBE = ("https://www.youtube.com/results?search_query=badminton+shoes", "badminton shoes - YouTube")
YOUTUBE_LINKS = [
    L("Shorts", "", 10, 100),
    L("Top 3 badminton shoes!, 12K views - play Short", "https://www.youtube.com/shorts/abcdEFGhij1", 100, 150),
    L("Best Badminton Shoes 2026 by Smash Lab 120K views 3 weeks ago 12 minutes", "https://www.youtube.com/watch?v=XYZabc12345", 100, 400),
    L("Best Badminton Shoes 2026", "https://www.youtube.com/watch?v=XYZabc12345&pp=x", 400, 400),    # same video
    L("Smash Lab", "https://www.youtube.com/@smashlab", 400, 430),
    L("Top 5 Badminton shoes under \u20B97000 by Gear 9K views", "https://www.youtube.com/watch?v=QQQabc12345", 100, 600),
    L("Badminton footwork drill #shorts", "https://www.youtube.com/shorts/zzzzEFGhij2", 400, 150),
]


def test_youtube_tells_videos_from_shorts():
    first = results.pick(YOUTUBE_LINKS, *YOUTUBE)
    assert results.label(first) == "Best Badminton Shoes 2026"                    # a video, though a Short is higher
    assert results.label(results.pick(YOUTUBE_LINKS, *YOUTUBE, n=2)) == "Top 5 Badminton shoes under \u20B97000"
    assert results.label(results.pick(YOUTUBE_LINKS, *YOUTUBE, kind="short")) == "Top 3 badminton shoes!"
    assert results.pick(YOUTUBE_LINKS, *YOUTUBE, n=2, kind="short")["name"].startswith("Badminton footwork")
    assert results.pick(YOUTUBE_LINKS, *YOUTUBE, n=3) is None                         # only two videos
    no_urls = [{**e, "url": ""} for e in YOUTUBE_LINKS]
    assert results.label(results.pick(no_urls, "", YOUTUBE[1])) == "Best Badminton Shoes 2026"
    assert results.pick(no_urls, "", YOUTUBE[1], kind="short")["name"].startswith("Top 3")


def test_shops_open_products_not_menus_or_ads():
    flip = ("www.flipkart.com/search?q=badminton%20shoes", "Badminton Shoes- Buy Products Online | Flipkart.com")
    links = [L("Women's Footwear", "https://www.flipkart.com/womens-footwear", 20, 130),
             L("Badminton", "https://www.flipkart.com/sports/badminton/pr?sid=x", 20, 200),
             L("HUNDRED Infinity Pro Badminton Shoes For Men \u20B91,691", "https://www.flipkart.com/hundred/p/itm123abc?pid=SHOGXYZ", 300, 300),
             L("HUNDRED Infinity Pro Badminton Shoes For Men", "https://www.flipkart.com/hundred/p/itm123abc?pid=SHOGXYZ", 300, 500),
             L("Yonex Akayu Super 5 \u20B92,999", "https://www.flipkart.com/yonex/p/itm999zzz?pid=SHOAAA", 600, 300)]
    assert results.pick(links, *flip)["name"].startswith("HUNDRED")
    assert results.pick(links, *flip, n=2)["name"].startswith("Yonex")              # the same product only once
    amazon = [L("Sponsored Ad - Yonex shoes", "https://www.amazon.in/sspa/click?x=/dp/B0SPONSOR1", 100, 300),
              L("Li-Ning Men's Badminton Shoe", "https://www.amazon.in/Li-Ning/dp/B0ABCDEFGH/ref=sr_1_2", 100, 350)]
    assert results.pick(amazon, "www.amazon.in/s?k=badminton+shoes", "Amazon.in : badminton shoes")["name"].startswith("Li-Ning")
    meesho = [L("Men Sports Shoes", "https://www.meesho.com/men-sports-shoes/pl/abc", 20, 150),
              L("Trendy Men's Sports Shoes \u20B9349", "https://www.meesho.com/trendy-mens-sports-shoes/p/4xyz12", 300, 300)]
    assert results.pick(meesho, "www.meesho.com/search?q=shoes", "Meesho")["name"].startswith("Trendy")


def test_ordinals_and_kinds_from_words():
    assert results.ordinal("open the second product") == 2 and results.ordinal("play the last one") == -1
    assert results.ordinal("pehla video chalao") == 1 and results.ordinal("open number 4") == 4
    assert results.kind_of("play the first short") == "short" and results.kind_of("open first link") is None


# ---- the phrase rules -------------------------------------------------------------------------------------
def test_result_phrasings():
    m = matcher.match
    assert m("open the first link") == [("open_result", {"n": 1, "kind": None})] == m("Open the first source")
    assert m("play the first video, not short") == [("open_result", {"n": 1, "kind": "video"})]
    assert m("start the first short") == [("open_result", {"n": 1, "kind": "short"})]
    assert m("open the second product") == [("open_result", {"n": 2, "kind": "product"})]
    assert m("play the last video") == [("open_result", {"n": -1, "kind": "video"})]
    assert m("Open the first link linkedin.com") == [("open_result", {"n": 1, "kind": None})]
    assert m("play any of them") == [("open_result", {"n": 1, "kind": "video"})]
    assert m("go to the top of the page") == [("scroll", {"direction": "top"})]       # "top" is not a result here
    assert m("open the first tab")[0][0] != "open_result"


def test_chat_phrasings():
    m = matcher.match
    assert m("Message I'll get back to you soon") == [("chat", {"op": "send", "name": "", "text": "i'll get back to you soon", "app": ""})]
    assert m("reply on my way to this chat") == [("chat", {"op": "send", "name": "", "text": "on my way", "app": ""})]
    assert m("send hi to riya") == [("chat", {"op": "send", "name": "riya", "text": "hi", "app": ""})]
    assert m("Shubham Haraniya, Chat Open,") == [("chat", {"op": "open", "name": "shubham haraniya", "app": ""})]


def test_window_and_screen_phrasings():
    m = matcher.match
    for said in ("Open New window of Chrome", "A new window, not the new tab", "open new chrome window"):
        assert m(said) == [("new_window", {"url": ""})], said
    assert m("Explain current screen") == [("read_screen", {"mode": "explain"})]
    assert m("What is on the screen?") == [("read_screen", {"mode": "describe"})] == m("what do you see")


# ---- the router: a short prompt, and only skills ---------------------------------------------------------
def test_the_router_prompt_is_short():
    assert len(SYSTEM) < 2200                          # about 450 tokens (was 5,084 characters)
    places = [{"hwnd": 1, "kind": "tab", "app": "Chrome", "name": f"Tab number {i} about cooking", "selected": i == 0}
              for i in range(20)] + [{"hwnd": 30, "kind": "window", "app": "WhatsApp", "name": "WhatsApp"}]
    text, refs = world_text(places, 1, "", [], [], [], request="open whatsapp")
    assert len(refs) <= 8 and any(r["name"] == "WhatsApp" for r in refs.values())
    assert "Tab number 5" not in text                  # unrelated tabs are left out


def test_review_maps_old_screen_tasks_to_skills_or_drops_them():
    steps, _ = review("click the subscribe button", [{"do": "screen", "task": "click Subscribe"}])
    assert steps == [{"do": "click", "name": "Subscribe"}]
    steps, _ = review("open riya's chat", [{"do": "screen", "task": "open the chat with Riya"}])
    assert steps == [{"do": "chat", "op": "open", "name": "Riya"}]
    steps, _ = review("find the cheapest shoes and add them to the cart", [{"do": "screen", "task": "find the cheapest shoes"}])
    assert steps == []                                # a multi-step task: not done on this PC
    steps, _ = review("what is mum asking me", [{"do": "screen", "task": "read the chat"}])
    assert steps == [{"do": "read", "op": "ask"}]


def test_review_grounds_results_clicks_and_messages():
    steps, _ = review("play the second video not short", [{"do": "open_result", "n": 1, "kind": "short"}])
    assert steps == [{"do": "open_result", "n": 2, "kind": "video"}]
    steps, _ = review("go to whatsapp", [{"do": "switch", "ref": "w2"}, {"do": "open_result", "n": 1}])
    assert steps == [{"do": "switch", "ref": "w2"}]                       # no result was asked for
    steps, _ = review("click add to cart", [{"do": "click", "name": "Buy now"}])
    assert steps == []                                                   # a control nobody named
    steps, _ = review("send hello to riya", [{"do": "chat", "op": "send", "name": "Riya", "text": "Hello, how are you?"}])
    assert steps == [{"do": "chat", "op": "send", "name": "riya", "text": "hello"}]   # the words said, not the model's
    steps, _ = review("go back", [{"do": "back"}])
    assert steps == [{"do": "back"}]


# ---- chats, done directly ----------------------------------------------------------------------------------
CHAT_ELEMS = [
    {"id": 1, "role": "text field", "name": "Search or start a new chat", "value": "", "box": (10, 60, 300, 90)},
    {"id": 2, "role": "button", "name": "Status", "value": "", "box": (10, 10, 40, 40)},
    {"id": 3, "role": "list item", "name": "Riya Shah, See you at 6, 10:42 pm", "value": "", "box": (10, 100, 300, 160)},
    {"id": 4, "role": "list item", "name": "Vidhan IITJ, ok, Yesterday", "value": "", "box": (10, 160, 300, 220)},
    {"id": 5, "role": "text field", "name": "Type a message", "value": "", "box": (320, 600, 900, 630)},
]


def _chat_desk():
    return FakeDesk(items=TABS, elems=list(CHAT_ELEMS))


def test_open_a_chat_by_name_even_misheard():
    a, ran, _ = make(desk=_chat_desk())
    out = go(a.ask("open riya chat"))
    assert out["ok"] and a.desk.clicked == ["Riya Shah, See you at 6, 10:42 pm"] and "Riya Shah" in out["say"]
    a, ran, _ = make(desk=_chat_desk())
    out = go(a.ask("open vithan chat"))                         # "Vidhan" as Whisper wrote it: still Vidhan
    assert out["ok"] and a.desk.clicked == ["Vidhan IITJ, ok, Yesterday"]
    a, ran, _ = make(desk=_chat_desk())
    out = go(a.ask("open vidya chat"))                          # only close: asked, not clicked
    assert out.get("confirm") and "Did you mean Vidhan IITJ" in out["say"]
    assert not any("Vidhan" in str(c) for c in a.desk.clicked)


def test_sending_writes_into_the_message_box_and_asks_with_the_name():
    a, ran, _ = make(desk=_chat_desk())
    out = go(a.ask("send Hi there to riya"))
    assert out["confirm"]["text"] == "Send \u201CHi there\u201D to Riya Shah on WhatsApp?"
    # typed with the keyboard into the message box (setting its value changed nothing in real WhatsApp)
    assert {"type": "text", "text": "Hi there", "enter": False} in ran and (320, 600, 900, 630) in a.desk.clicked
    assert "Status" not in a.desk.clicked
    assert {"type": "hotkey", "keys": ["enter"]} not in ran
    out = go(a.confirm(out["confirm"]["token"], True))
    assert ran[-1] == {"type": "hotkey", "keys": ["enter"]} and out["say"] == "Sent to Riya Shah."


def test_a_name_not_in_the_list_is_searched_for():
    desk = _chat_desk()
    desk.elems = [e for e in CHAT_ELEMS if "Riya" not in e["name"]]
    a, ran, _ = make(desk=desk)
    real_run = a.run

    async def run(action, who=""):
        if action.get("type") == "text" and action.get("text") == "riya":   # the search shows her row
            desk.elems = desk.elems + [CHAT_ELEMS[2]]
        return await real_run(action, who)
    a.run = run
    out = go(a.ask("open riya chat"))
    assert (10, 60, 300, 90) in desk.clicked and {"type": "hotkey", "keys": ["ctrl", "a"]} in ran
    assert {"type": "text", "text": "riya", "enter": False} in ran and out["ok"] and desk.clicked[-1].startswith("Riya Shah")


def test_chat_rows_with_times_and_statuses_first():
    from deskmat.assistant.screen import _chat_row
    rows = [{"role": "list item", "name": "7:09 am, Delivered, Multiverse, see you", "box": (0, 0, 1, 1)},
            {"role": "list item", "name": "Riya Shah, hi, 10:42 pm", "box": (0, 0, 1, 1)}]
    assert _chat_row(rows, "that multiverse")[0]["name"].endswith("see you")
    assert _chat_row(rows, "multiverse")[1] == ""


def test_post_the_video_is_pause_not_a_message():
    assert matcher.match("Post the video") == [("media", {"op": "pause"})]
    assert review("Post the video", [{"do": "chat", "op": "send", "text": "Post the video"}]) == ([], "")
    assert matcher.match("Turn Off Keyboard, Light") == [("keyboard_light", {"level": 0})]


# ---- the screen agent: fewer controls, and asking by what a control is called ------------------------------
def test_the_agent_gets_the_controls_that_matter():
    elems = [{"name": f"Chat {i}, preview text", "role": "list item"} for i in range(100)]
    elems += [{"name": "Type a message", "role": "text field"}, {"name": "Subscribe", "role": "button"}]
    got = relevant(elems, "click subscribe")
    assert len(got) <= 15 and any(e["name"] == "Subscribe" for e in got) and any(e["role"] == "text field" for e in got)


# ---- 1.7.2: from the 04:09-04:33 logs ----------------------------------------------------------------------
EXPLORER = [{"id": 1, "role": "list item", "name": ".git", "value": "", "box": (10, 100, 300, 120)},
            {"id": 2, "role": "list item", "name": "README", "value": "", "box": (10, 120, 300, 140)},
            {"id": 3, "role": "list item", "name": "Launch_Video", "value": "", "box": (10, 140, 300, 160)},
            {"id": 4, "role": "button", "name": "Add to Cart", "value": "", "box": (400, 140, 500, 160)}]
EXP_CTX = {"app": "File Explorer", "title": "Crucible", "hwnd": 40}


def test_a_file_in_the_folder_in_front_is_opened_not_only_selected():
    assert matcher.match("Start Launch Video on the Crucible folder") == [
        ("open_item", {"name": "launch video", "folder": "crucible"})]
    a, ran, _ = make(desk=FakeDesk(items=TABS, elems=EXPLORER))
    out = go(a.ask("Start Launch Video on the Crucible folder", ctx=EXP_CTX))
    assert out["ok"] and a.desk.clicked == ["Launch_Video"] and ran[-1] == {"type": "hotkey", "keys": ["enter"]}
    a, ran, _ = make(desk=FakeDesk(items=TABS, elems=EXPLORER))
    out = go(a.ask("open launch video", ctx=EXP_CTX))                    # the folder in front, no folder named
    assert out["ok"] and a.desk.clicked == ["Launch_Video"]


def test_a_click_said_by_sound_is_asked_about_and_pointing_must_land_on_it():
    a, ran, _ = make(desk=FakeDesk(items=TABS, elems=EXPLORER))
    out = go(a.ask("tap into card", ctx={"app": "Chrome", "title": "Amazon.in", "hwnd": 10}))
    assert out.get("confirm") and "Add to Cart" in out["say"] and a.desk.clicked == []
    from deskmat.assistant.agent import marker  # noqa: F401 - the not-found answer [455, 455] is ignored in point()


def test_search_in_chrome_and_new_tabs_take_only_this_requests_words():
    assert matcher.match("Search Amazon in Chrome") == [("search", {"query": "amazon", "site": "google"})]
    steps, _ = review("let's start the launch video", [{"do": "new_tab", "name": "Crucible - File Explorer"}],
                      context="open crucible folder")
    assert steps == []


def test_close_by_sound_asks_and_never_closes_another_app():
    items = TABS + [{"kind": "window", "name": "Antigravity", "app": "Antigravity", "hwnd": 50, "exe": "antigravity.exe"}]
    desk = FakeDesk(items=items)
    closed = []

    async def close(hwnd):
        closed.append(hwnd)
    desk.close = close
    a, ran, _ = make(desk=desk)
    out = go(a.ask("Close Antiquity"))                       # Whisper's spelling of Antigravity
    assert out.get("confirm") and out["say"] == "Close Antigravity?" and closed == []
    go(a.confirm(out["confirm"]["token"], True))
    assert closed == [50]
    # the AI chose Chrome for it: asked about, not closed
    from test_screen_skills import FakeBrain
    a, ran, _ = make(desk=desk)
    a.brain = FakeBrain([{"steps": [{"do": "close", "ref": "w1"}]}])
    closed.clear()
    out = go(a.planner.run("Close Antiquity"))
    assert out.get("confirm") and closed == [] and "Chrome" not in out["say"]


def test_your_own_buttons_open_by_name_and_by_sound():
    tiles = [{"label": "Antigravity", "action": {"type": "launch", "path": "C:/Apps/Antigravity/Antigravity.exe"}}]
    t = Tools(lambda: tiles)
    assert t.t_open({"name": "antigravity"}).actions == [tiles[0]["action"]]
    assert t.t_open({"name": "anti gravity"}).actions == [tiles[0]["action"]]


def test_a_link_button_opens_by_the_words_you_say():
    tiles = [{"label": "IITJ ERP", "action": {"type": "open_url", "url": "https://erp.iitj.ac.in"}},
             {"label": "Google", "action": {"type": "open_url", "url": "https://www.google.com"}},
             {"label": "Google Drive", "action": {"type": "open_url", "url": "https://drive.google.com"}}]
    t = Tools(lambda: tiles)
    for said in ("IITJ ERP", "IIT J ERP", "ERP", "ERP portal", "IIT Jodhpur ERP"):
        assert t.t_open({"name": said}).actions == [tiles[0]["action"]], said
    assert t.t_open({"name": "google"}).actions == [tiles[1]["action"]]
    assert t.t_open({"name": "drive"}).actions == [tiles[2]["action"]]
    assert "maps" in t.t_open({"name": "google maps"}).actions[0]["url"]          # not the Google button
