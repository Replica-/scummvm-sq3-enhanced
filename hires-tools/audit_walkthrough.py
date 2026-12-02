"""Check walkthrough sentences against what the verb bar offers (from SCI_DUMP_PHRASES output).
For each sentence (verb + optional object), find the scripts whose Said patterns accept it, and say how
the bar reaches it: the hand / item window (doing-verbs), the look icon, or nothing.
usage: audit_walkthrough.py PHRASES.tsv "get reactor" "climb ladder" ..."""
import sys

rows = []
for line in open(sys.argv[1], encoding='utf-8', errors='replace'):
    p = line.rstrip('\n').split('\t')
    if len(p) < 5:
        continue
    rows.append({'script': int(p[0]), 'text': p[1], 'verbs': set(filter(None, p[2].split(','))),
                 'dobj': set(filter(None, p[3].split(','))), 'iobj': set(filter(None, p[4].split(',')))})

# kept in step with VerbBar::actionsFor
NOT_ACTIONS = {'look', 'smell', 'listen', 'talk', 'ask', 'tell', 'inventory', 'save', 'restore', 'restart', 'quit',
               'pause', 'help'}
NOT_VERBS = {'in', 'into', 'at', 'on', 'off', 'up', 'down', 'out', 'around', 'below', 'beneath', 'under', 'over',
             'through', 'behind', 'inside', 'near', 'beside', 'across', 'along', 'from', 'to', 'with', 'about', 'above',
             'qa', 'tp'}
LOOKS = {'look', 'examine', 'check', 'inspect', 'see', 'read', 'search'}


def offered(r):
    first = r['text'].split(' ')[0] if r['text'] else ''
    if not r['verbs'] or r['verbs'] & NOT_ACTIONS or first in NOT_VERBS or '{' in r['text'] or '*' in r['text']:
        return False
    return r['script'] < 900


ok = 0
for s in sys.argv[2:]:
    w = s.split()
    verb, rest = w[0], [x for x in w[1:] if x not in ('the', 'a', 'in', 'at', 'on', 'into', 'with', 'to')]
    hits = [r for r in rows if verb in r['verbs'] and all(x in r['dobj'] | r['iobj'] for x in rest)
            and (rest or not r['dobj'])]
    if not hits:
        print('%-22s NOT UNDERSTOOD by any script (the game would not take it typed either)' % s)
        continue
    bar = [r for r in hits if offered(r)]
    if bar:
        ok += 1
        print('%-22s hand/item window: "%s" (script %s)' % (s, bar[0]['text'], ', '.join(sorted({str(r['script']) for r in bar}))))
    elif verb in LOOKS:
        print('%-22s look icon only if the room names "%s" (script %s)' % (s, ' '.join(rest) or '-', hits[0]['script']))
    else:
        print('%-22s understood (script %s) but NOT offered by the bar' % (s, ', '.join(sorted({str(r['script']) for r in hits}))))
print('%d of %d sentences reachable from the hand / item window' % (ok, len(sys.argv) - 2))
