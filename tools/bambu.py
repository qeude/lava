#!/usr/bin/env python3
# Writes page/bambu.txt and page/bambu-en.txt, the French and English words of the faults of a Bambu Lab A1 mini, and page/bambu.pem, who vouches for the printers.
#   git clone --depth 1 https://github.com/greghesp/ha-bambulab ~/.cache/bambu/ha-bambulab; tools/bambu.py
import json, os, shutil

FROM = os.path.expanduser('~/.cache/bambu/ha-bambulab/')
TO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'page/')
# The parts this printer has: its boards, its spool holders, the watch over a print. The others belong to larger ones.
PARTS = ('0300', '0500', '0501', '0502', '0503', '0700', '07FE', '07FF', '0C00', '1200', '1201', '1202', '1203', '12FF')
for language, name in ('fr', 'bambu.txt'), ('en', 'bambu-en.txt'):
    out = {}
    for group in json.load(open(FROM + 'scripts/hms_error_text/hms_' + language + '.json')).values():
        for code, texts in group.items():
            if code.startswith(PARTS):
                # What is said of this model, else of all.
                said = next((t for t, models in texts.items() if 'A1MINI' in models), None) or next((t for t, models in texts.items() if not models), None)
                if said and said.strip(): out[code] = ' '.join(said.split())
    open(TO + name, 'w').write(''.join(f'{k} {out[k]}\n' for k in sorted(out)))
shutil.copyfile(FROM + 'custom_components/bambu_lab/pybambu/certs/bambu.cert', TO + 'bambu.pem')
