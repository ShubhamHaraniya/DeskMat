"""50 sample commands for `python -m deskmat.assistant --batch`.

Each is (command, expected): expected is the action type the first step should produce ("volume", "open_url"...),
"confirm" for something that must ask first, "say" for an answer with no action, "ai" for anything the AI may
handle as it likes (only checked for not failing), or "none" for a request that should do nothing.
"""

SAMPLES: list[tuple[str, str]] = [
    # --- sound, screen, keyboard light (built-in) ---
    ("set volume to 30", "volume"),
    ("volume 75", "volume"),
    ("turn down the volume", "volume"),
    ("i can barely hear anything", "ai"),
    ("mute", "volume"),
    ("unmute the mic", "volume"),
    ("brightness 40", "brightness"),
    ("turn up the brightness", "brightness"),
    ("keyboard light 2", "kbd_light"),
    ("turn off keyboard light", "kbd_light"),
    # --- typos ---
    ("turn down volumnnn", "volume"),
    ("opwn chrome", "launch"),
    ("brigtness 60", "brightness"),
    ("keybord light max", "kbd_light"),
    ("pleeease pause", "media"),
    # --- media ---
    ("pause video", "media"),
    ("next song", "media"),
    ("go back to the song before this one", "ai"),
    ("what's playing", "say"),
    # --- opening apps, sites, folders ---
    ("open youtube", "open_url"),
    ("open linkedin", "open_url"),
    ("open vs code", "any"),
    ("open spotify", "any"),
    ("go to github.com", "open_url"),
    ("open this pc", "launch"),
    ("open downloads", "open_path"),
    ("open project folder in desktop", "open_path"),
    ("open deskmat folder", "open_path"),
    # --- searching ---
    ("play lofi in youtube music", "open_url"),
    ("play arijit singh songs on spotify", "open_url"),
    ("watch mkbhd on youtube", "open_url"),
    ("search for python asyncio tutorial", "open_url"),
    ("find wireless earbuds on amazon", "open_url"),
    ("look up taj mahal on wikipedia", "open_url"),
    # --- the PC ---
    ("lock the pc", "system"),
    ("take a screenshot", "any"),
    ("open task manager", "any"),
    ("get rid of all these windows", "ai"),
    ("how is the pc doing", "say"),
    ("what buttons do i have", "say"),
    ("type hello world and press enter", "text"),
    ("press ctrl shift esc", "hotkey"),
    # --- must ask first (the batch always answers No) ---
    ("shut down in 5 minutes", "confirm"),
    ("restart the computer", "confirm"),
    # --- several at once ---
    ("pause and lock the pc", "media"),
    ("volume 20, brightness 30 and keyboard light off", "volume"),
    # --- chat ---
    ("hello", "say"),
    # --- loose requests: the AI decides ---
    ("i'm going to sleep, turn everything down", "ai"),
    ("it is way too bright, i can barely see", "ai"),
    ("put on some relaxing music on youtube and make it a bit quieter", "ai"),
]
