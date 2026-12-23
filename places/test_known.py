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
GONE = [('en', 'Le Gavroche was a restaurant at 43 Upper Brook Street in Mayfair, London.'), ('en', "Lloyd's Coffee House was a significant meeting place in London in the 17th and 18th centuries."), ('en', 'The Ryugyong Hotel (sometimes spelled as Ryu-Gyong Hotel) is an unfinished 105-story skyscraper in Pyongyang.'), ('en', 'The President\'s Guest House, commonly known as Blair House, is an official residence in Washington, D.C.'), ('en', 'Akasaka Palace, or the State Guest House, is one of the two state guest houses of the government of Japan.'), ('fr', "L'hôtel Moderne était un hôtel de Paris."), ('de', 'Das Hotel Excelsior war ein Luxushotel in Berlin.')]
OPEN = [('en', 'The Hotel Chelsea (also known as the Chelsea Hotel) is a hotel at 222 West 23rd Street in Manhattan. It was built between 1883 and 1884.'), ('en', 'Raffles Hotel is a British colonial-style luxury hotel in Singapore. It was established by Armenian hoteliers in 1887.'), ('en', 'Parador de Granada is a hotel located in a former convent in the Alhambra.'), ('fr', "L'hôtel Ritz est un hôtel de luxe situé à Paris. Il était"), ('de', 'Das Hotel Adlon (1907 bis 1945 war es) ist ein Hotel in Berlin.'), ('en', '')]
bad += [f'should be gone: {t[:50]}' for la, t in GONE if not k.says_gone(la, t)] + [f'should be open: {t[:50]}' for la, t in OPEN if k.says_gone(la, t)]
print('\n'.join(bad) or f'{len(YES) + len(NO) + 5 + len(GONE) + len(OPEN)} ok')
sys.exit(1 if bad else 0)
