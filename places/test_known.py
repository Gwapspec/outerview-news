"""The names rule of known.py: the same place under two names, and two places under a like one.
    python3 -I places/test_known.py"""
import importlib.util
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
for missing in ('duckdb', 'opening_hours'):  # the rule needs neither
    try:
        __import__(missing)
    except ImportError:
        sys.modules[missing] = types.ModuleType(missing)
spec = importlib.util.spec_from_file_location('known', os.path.join(HERE, 'known.py'))
k = importlib.util.module_from_spec(spec)
spec.loader.exec_module(k)
h = k.load('hours')
paris = {'paris'}
YES = [('Hôtel Ritz Paris', 'Ritz Paris'), ('The Beekman', 'The Beekman, A Thompson Hotel'), ('Hôtel de Crillon', 'Hotel de Crillon'), ('Le Meurice', 'Hôtel Le Meurice'), ('Le Procope', 'Le Procope'), ('Hotel Lutetia', 'Lutetia Paris')]
NO = [('Hôtel de Paris', 'Hôtel du Loiret'), ('Hotel Paris', 'Paris Hotel Bar'), ('Ritz Paris', 'Ritz Club'), ('Grand Hotel', 'Grand Central Hotel'), ('Le Grand Véfour', 'Le Grand Colbert')]
bad = [f'same: {a} / {b}' for a, b in YES if not k.one_place(a, b, h, paris)] + [f'not the same: {a} / {b}' for a, b in NO if k.one_place(a, b, h, paris)]
for f, want in (('Ritz Paris 2014.jpg', True), ('Hotel Adlon 1926.jpg', False), ('Logo Hotel X.png', False), ('Adlon map.jpg', False), ('Hotel Cairo circa 1900.jpg', False)):
    ok = not k.NOT_A_PHOTO.search(f) and not k.OLD.search(f)
    if ok != want:
        bad.append(f'picture: {f}')
print('\n'.join(bad) or f'{len(YES) + len(NO) + 5} ok')
sys.exit(1 if bad else 0)
