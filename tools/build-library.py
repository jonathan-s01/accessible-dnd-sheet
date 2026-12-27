#!/usr/bin/env python3
"""Builds public/lib/*.json from openly licensed game text. Run: python3 tools/build-library.py [folder with saved downloads]

Only sources that allow reuse with credit (Creative Commons Attribution) go in. Anything else is skipped.
Do not add text from other books, from Stormlight, or from virtual tabletop modules that have it "with permission".
"""
import json, os, re, sys, urllib.request

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'public', 'lib')
CACHE = sys.argv[1] if len(sys.argv) > 1 else None
CC4 = 'https://creativecommons.org/licenses/by/4.0'

CREDITS = []

def fetch(url):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'sheet-library-builder'}), timeout=90))

def open5e(doc, kind):
    saved = CACHE and os.path.join(CACHE, f'{doc}.{kind}.json')
    if saved and os.path.exists(saved): rows = json.load(open(saved))
    else:
        rows, url = [], f'https://api.open5e.com/v2/{kind}/?document__key={doc}&limit=500'
        while url:
            page = fetch(url); rows += page['results']; url = page['next']
    assert all(r['document']['key'] == doc for r in rows)
    return rows

def unsquash(line):
    """Some tables arrive with all their rows on one line. Put each row on its own line."""
    sep = re.search(r'\|(?:\s*:?-{2,}:?\s*\|)+', line)
    if not sep or line.startswith('|'): return line
    row = r'\|(?:[^|]*\|){%d}' % (sep.group().count('|') - 1)
    m = re.search(r'(?:' + row + r'\s?)+', line)
    before = re.sub(r'\s*(Table: .*?)\s*$', r'\n\n\1', line[:m.start()])
    return before + '\n\n' + '\n'.join(x.strip() for x in re.findall(row, m.group())) + '\n\n' + unsquash(line[m.end():].strip())
def frame(lines):
    """Give every table row its outer bars, and move a title off the header row."""
    out = list(lines)
    for i, l in enumerate(lines):
        if not i or not re.fullmatch(r'\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*', l) or '|' not in l: continue
        head = lines[i - 1]
        if l.lstrip().startswith('|'):
            if '|' in head and not head.lstrip().startswith('|'):
                at = head.index('|'); out[i - 1] = head[:at].rstrip() + '\n\n' + head[at:] if head.count('|') == l.count('|') else '| ' + head
        else:
            for j in range(i - 1, len(lines)):
                if '|' not in lines[j]: break
                out[j] = '| ' + lines[j].strip() + ' |'
    return out
def tidy(t):
    t = '\n'.join(frame('\n'.join(unsquash(re.sub(r'^>\s?', '', l)) for l in (t or '').replace('\r', '').split('\n')).split('\n')))
    return re.sub(r'\n{3,}', '\n\n', re.sub(r'(?m)^Table: (.+)$', r'**\1**', t)).strip()
def cap(s): return s[:1].upper() + s[1:]
def when(s):
    s = re.sub(r'^(\d+)([a-z])', r'\1 \2', s.replace('-', ' '))
    return cap(re.sub(r'^([2-9]|\d\d+) (minute|hour|day)$', r'\1 \2s', s))
def entry(name, desc='', group='', values=None, **more):
    e = {'n': name, 'd': tidy(desc)}
    if group: e['g'] = group
    if values: e['v'] = {k: v for k, v in values.items() if v not in ('', None, False)}
    e.update(more); return e
def number(s): return f'{float(s or 0):g}'
def cost(gp):
    gp = float(gp or 0)
    return '' if not gp else f'{gp:g} GP' if gp >= 1 else f'{gp * 10:g} SP' if gp >= .1 else f'{gp * 100:g} CP'

def dnd(doc, name, credit):
    kinds = []
    cantrips, spells = [], []
    for s in open5e(doc, 'spells'):
        parts = [x for x, on in (('V', s['verbal']), ('S', s['somatic']), ('M', s['material'])) if on]
        comp = ', '.join(parts) + (f" ({s['material_specified']})" if s['material'] and s['material_specified'] else '')
        d = f"{s['school']['name']}. Components: {comp}.\n\n{s['desc']}" + (f"\n\n**At higher levels.** {s['higher_level']}" if s['higher_level'] else '')
        if s['reaction_condition']: d = f"Reaction: {s['reaction_condition']}\n\n" + d
        v = {'Damage': s['damage_roll'], 'Casting time': when(s['casting_time']), 'Range': s['range_text'], 'Duration': when(s['duration']), 'Concentration': s['concentration'], 'Ritual': s['ritual']}
        if s['level']: v['Level'] = str(s['level'])
        (spells if s['level'] else cantrips).append(entry(s['name'], d, f"Level {s['level']}" if s['level'] else 'Cantrip', v, c=sorted(c['name'] for c in s['classes'])))
    kinds += [{'id': 'cantrips', 'title': 'Cantrips', 'to': 'cantrips', 'entries': cantrips}, {'id': 'spells', 'title': 'Spells', 'to': 'spells', 'entries': spells}]

    classes, feats = [], []
    order = {f'{i}{x}': i for i, x in zip(range(1, 10), ['st', 'nd', 'rd'] + ['th'] * 6)}
    for c in open5e(doc, 'classes'):
        parent = (c.get('subclass_of') or {}).get('name')
        table, slots, about = {}, {}, []
        for f in c['features']:
            cells = f['data_for_class_table']
            if cells and f['name'] in order:
                for x in cells: slots.setdefault(x['level'], [0] * 9)[order[f['name']] - 1] = int(re.sub(r'\D', '', x['column_value']) or 0)
            elif cells:
                for x in cells: table.setdefault(x['level'], {})[f['name']] = x['column_value']
            elif f['desc'] and 'Spell List' not in f['name']:
                levels = sorted({g['level'] for g in f['gained_at']})
                if levels: feats.append(entry(f['name'], f['desc'], c['name'], {'Source': f"{c['name']} {levels[0]}"}, l=levels, k=c['name']))
                else: about.append(f"### {f['name']}\n\n{f['desc']}")
        for lv, row in table.items(): # Warlocks have one row of slots, all of the same level
            if 'Slot Level' in row and 'Spell Slots' in row:
                slots[lv] = [0] * 9; slots[lv][order[row['Slot Level']] - 1] = int(row['Spell Slots'])
        classes.append(entry(c['name'], '\n\n'.join(filter(None, [c['desc']] + about)), parent or 'Classes', parent=parent or '', table={str(k): v for k, v in sorted(table.items())}, slots={str(k): v for k, v in sorted(slots.items())}))
    feats.sort(key=lambda e: (e['k'], e['l'][0], e['n']))
    kinds += [{'id': 'classes', 'title': 'Classes', 'entries': classes}, {'id': 'features', 'title': 'Class features', 'to': 'features', 'entries': feats}]

    kinds.append({'id': 'feats', 'title': 'Feats', 'to': 'features', 'entries': [entry(f['name'], '\n\n'.join(filter(None, [f"Prerequisite: {f['prerequisite']}" if f.get('prerequisite') else '', f['desc'], *(b['desc'] for b in f['benefits'])])), f.get('type') or 'Feat', {'Source': 'Feat'}) for f in open5e(doc, 'feats')]})
    kinds.append({'id': 'species', 'title': 'Species', 'to': 'features', 'entries': [entry(s['name'], '\n\n'.join([s.get('desc') or ''] + [f"**{t['name']}.** {t['desc']}" for t in s['traits']]), '', {'Source': 'Species'}) for s in open5e(doc, 'species')]})
    kinds.append({'id': 'backgrounds', 'title': 'Backgrounds', 'to': 'features', 'entries': [entry(b['name'], '\n\n'.join([b.get('desc') or ''] + [f"**{x['name']}.** {x['desc']}" for x in b['benefits']]), '', {'Source': 'Background'}) for b in open5e(doc, 'backgrounds')]})

    weapons = []
    for w in open5e(doc, 'weapons'):
        props = [p['property']['name'] for p in w['properties']]
        ab = 'max(str_mod, dex_mod)' if 'Finesse' in props else 'dex_mod' if 'Ammunition' in props else 'str_mod'
        text = [f"{'Simple' if w['is_simple'] else 'Martial'} weapon."] + [f"**{p['property']['name']}{' (' + p['detail'] + ')' if p['detail'] else ''}.** {p['property']['desc'] or ''}" for p in w['properties']]
        mastery = next((p['property']['name'] for p in w['properties'] if p['property']['type'] == 'Mastery'), '')
        reach = f"{w['range']:g}/{w['long_range']:g} ft." if w['range'] else 'Reach 10 ft.' if 'Reach' in props else '5 ft.'
        weapons.append(entry(w['name'], '\n\n'.join(text), 'Simple' if w['is_simple'] else 'Martial', {'To hit': ab + ' + prof', 'Damage': (w['damage_dice'] or '0') + ' + ' + ab, 'Damage type': (w['damage_type'] or {}).get('name'), 'Range': reach, 'Mastery': mastery}))
    kinds.append({'id': 'weapons', 'title': 'Weapons', 'to': 'attacks', 'entries': weapons})

    gear, seen = [], set()
    for a in open5e(doc, 'armor'):
        d = f"Armor Class {a['ac_display']}." + (f" Needs Strength {a['strength_score_required']}." if a['strength_score_required'] else '') + (' Disadvantage on Stealth.' if a['grants_stealth_disadvantage'] else '')
        gear.append(entry(a['name'], d, 'Armor')); seen.add(a['name'])
    for i in open5e(doc, 'items'):
        n = re.sub(r' \([\d,]+ [CSGP]P\)$', '', i['name'])
        if i['weapon'] or i['armor'] or n in seen: continue
        price = cost(i['cost'])
        gear.append(entry(n, '\n\n'.join(filter(None, [f'Cost: {price}.' if price else '', i['desc']])), i['category']['name'], {'Weight': number(i['weight']) if float(i['weight'] or 0) else ''}))
    kinds.append({'id': 'gear', 'title': 'Gear', 'to': 'gear', 'entries': gear})

    magic = {}
    for m in open5e(doc, 'magicitems'): # one entry instead of one per kind of weapon or armor
        base = m['name'].split(' (')[0]; key = (base, m['desc'], (m['rarity'] or {}).get('name'))
        if key in magic: magic[key]['more'] = True; continue
        rarity = (m['rarity'] or {}).get('name') or ''
        magic[key] = entry(m['name'], f"{m['category']['name']}, {rarity.lower()}." + (' Needs attunement.' if m['requires_attunement'] else '') + '\n\n' + m['desc'], rarity, base=base)
    for e in magic.values():
        if e.pop('more', False): e['n'] = e['base']
        del e['base']
    kinds.append({'id': 'magic', 'title': 'Magic items', 'to': 'gear', 'entries': list(magic.values())})
    save(doc.replace('srd-', 'dnd'), name, credit, kinds)

def ironsworn(slug, name, credit):
    saved = CACHE and os.path.join(CACHE, slug + '.json')
    d = json.load(open(saved)) if saved and os.path.exists(saved) else fetch(f'https://raw.githubusercontent.com/rsek/datasworn/main/datasworn/{slug}/{slug}.json')
    def text(t):
        t = re.sub(r'\[([^\]]+)\]\((?:id|datasworn):[^)]*\)', r'\1', t or '').replace('__', '**')
        return tidy(re.sub(r'\{\{[^}]*\}\}', '', t))
    def ok(x): return x['_source']['license'].rstrip('/') == CC4 # some parts of Ironsworn are non-commercial only; leave them out
    assets, moves = [], []
    for g in d['assets'].values():
        for a in g['contents'].values():
            if not ok(a): continue
            body = ([text(a['requirement'])] if a.get('requirement') else []) + [f"**Ability {i + 1}{' (starts on)' if b['enabled'] else ''}.** {text(b['text'])}" for i, b in enumerate(a['abilities'])]
            assets.append(entry(a['name'], '\n\n'.join(body), a['category'], {'Kind': a['category']}))
    for g in d['moves'].values():
        moves += [entry(m['name'], text(m['text']), g['name']) for m in g['contents'].values() if ok(m)]
    save('ironsworn' if slug == 'classic' else slug, name, credit, [{'id': 'assets', 'title': 'Assets', 'to': 'assets', 'entries': assets}, {'id': 'moves', 'title': 'Moves', 'entries': moves}])

def save(file, name, credit, kinds):
    os.makedirs(OUT, exist_ok=True)
    kinds = [k for k in kinds if k['entries']]
    for k in kinds:
        if k['id'] != 'features': k['entries'].sort(key=lambda e: e['n'])
    path = os.path.join(OUT, file + '.json')
    json.dump({'name': name, 'credit': credit, 'kinds': kinds}, open(path, 'w'), ensure_ascii=False, separators=(',', ':'))
    CREDITS.append({'name': name, 'credit': credit})
    json.dump(CREDITS, open(os.path.join(OUT, 'credits.json'), 'w'), ensure_ascii=False)
    print(file, os.path.getsize(path) // 1000, 'KB', {k['title']: len(k['entries']) for k in kinds})

if __name__ == '__main__':
    changed = ' Collected by Open5e; reformatted for this app.'
    dnd('srd-2024', 'D&D 2024 free rules', 'This work includes material from the System Reference Document 5.2.1 (“SRD 5.2.1”) by Wizards of the Coast LLC, available at https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under the Creative Commons Attribution 4.0 International License, available at https://creativecommons.org/licenses/by/4.0/legalcode.' + changed)
    dnd('srd-2014', 'D&D 2014 free rules', 'This work includes material taken from the System Reference Document 5.1 (“SRD 5.1”) by Wizards of the Coast LLC and available at https://dnd.wizards.com/resources/systems-reference-document. The SRD 5.1 is licensed under the Creative Commons Attribution 4.0 International License available at https://creativecommons.org/licenses/by/4.0/legalcode.' + changed)
    lic = ', used under the Creative Commons Attribution 4.0 International License, https://creativecommons.org/licenses/by/4.0/. Collected by the Datasworn project; reformatted for this app.'
    ironsworn('classic', 'Ironsworn', 'Moves and assets are from Ironsworn by Shawn Tomkin, https://www.ironswornrpg.com' + lic)
    ironsworn('starforged', 'Ironsworn: Starforged', 'Moves and assets are from Ironsworn: Starforged by Shawn Tomkin, https://www.ironswornrpg.com' + lic)
