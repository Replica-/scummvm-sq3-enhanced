"""Hand-set faces for klein_coarse.py's half-detail heads: (first old rows, new rows), one letter per art pixel.
Dots match anything and are left alone; '_' in a new row clears the pixel."""
COL = {'a': (18, 14, 18), 'b': (250, 224, 150), 'c': (234, 192, 96), 'd': (206, 154, 66), 'e': (160, 112, 44),
       'f': (243, 163, 130), 'g': (200, 104, 84), 'h': (240, 240, 236), 'i': (150, 72, 56), 'j': (224, 134, 106),
       'k': (92, 48, 40), 'l': (34, 30, 34), 'q': (252, 188, 156), 'r': (120, 52, 28)}
FACES = [
    # walking sideways
    (['abcccccccaafaaa', 'adcccccccffaaaa', 'adcccccddfffgfa', 'adeccaaddffhhffa'],
     ['abccccccccfffja', 'adcccccccffkkka', 'adcccccddfffffa', 'adeccaaddffhaffa']),
    (['aeeeeggfffffa'], ['aeeeeggfffkka']),
    # climbing out and looking about
    (['adcaffjaaaaadda'], ['adcdffffffdddda']),
    (['adafhaaffaaqada'], ['adafhafffahfada']),
    (['ajjffffflfffaja'], ['ajjffffffgffaja']),
    (['ajffffffffa', '.afffffffa.', '.aafffffa..'], ['ajffkkkfffa', '...........', '...........']),
    (['adafahjffaafada'], ['adafhafffahfada']),
    (['adajjlffaljfdda', 'adafaaffaaffdda'], ['adajkkfffkkfdda', 'adafhafffahfdda']),
    (['aeafkkfffffaa', 'aaaffhffjafaa'], ['aeafkkfkkffaa', 'aaafhafahffaa']),
    (['ajfffffffa', '.afffgffa.'], ['ajffkkkffa', '.affffffa.']),
    (['aaahahffhaaea'], ['aaahafffahaea']),
    (['ajqfffffa'], ['ajfkkkffa']),
    (['adcccccajaaggaa', 'adcccccffjajja.', 'adccccaffhaffa.', 'adcaacaffhfffa.'],
     ['adcccccdffffgaa', 'adcccccffkkkja.', '...............', 'adcaacaffffffa.']),
    (['aagggggfffa'], ['aagggggfkka']),
    (['aeafaaffffafaea', 'aaaffaffffafaaa'], ['aeafhaffffahaea', 'aaafffffffffaaa']),
    (['aeajfjfaaaafada', 'aeejffffffffada', 'aeejaaffffafada', 'aaajfahfffahaaa'],
     ['aeafkkfffkkfada', '...............', 'aeejffffffffada', 'aaajfhafffahaaa']),
]
# towards us: found by its hair and brows, then drawn whole (15 columns)
FRONT_NEW = ['addeedcddeddeda', 'adefffffffffdea', 'adefiiqqqiifdea', 'aajfhaqqqahfjaa', '_ajjqqqqqqqjja_', '_aajqqqqqqqjaa_',
             '__ajqqqjqqqja__', '__ajqqqqqqqja__']


def fix(a, name):
    """a: half-size RGBA array, changed in place. Returns how many faces were set."""
    inv = {v: k for k, v in COL.items()}
    grid = [''.join('_' if p[3] == 0 else inv.get(tuple(int(v) for v in p[:3]), '?') for p in r) for r in a[:44]]

    def put(y, x, rows):
        for dy, r in enumerate(rows):
            for dx, ch in enumerate(r):
                if ch == '_':
                    a[y + dy, x + dx] = 0
                elif ch != '.':
                    a[y + dy, x + dx] = (*COL[ch], 255)

    n = 0
    if name.startswith('view_000/loop_02'):
        # the brow row is the same in every step
        hit = [(y, r.find('adeaqrqqqqqfaea')) for y, r in enumerate(grid) if 'adeaqrqqqqqfaea' in r]
        for y, x in hit[:1]:
            put(y - 2, x, FRONT_NEW)
            n += 1
        return n
    for old, new in FACES:
        w = len(old[0])
        same = lambda s, o: all(c == '.' or c == d for c, d in zip(o, s))
        for y in range(len(grid) - len(old)):
            for x in range(len(grid[0]) - w + 1):
                if all(same(grid[y + k][x:x + w], o) for k, o in enumerate(old)):
                    put(y, x, new)
                    n += 1
    return n
