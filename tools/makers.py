#!/usr/bin/env python3
# Writes page/makers.txt, which Lava reads when it pairs a Matter device: who may vouch for makers, then the names of the makers.
#   npm pack @matter/dcl-data && tar xf matter-dcl-data-*.tgz && tools/makers.py package/data
# The list is that of the Connectivity Standards Alliance, as matter.js publishes it. A line is either the mark and the key of an
# authority, in hexadecimal, or the number and the name of a maker.
import json, os, sys
from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
data, out = sys.argv[1], []
for line in open(os.path.join(data, 'paa-roots.jsonl')):
    r = json.loads(line)
    if r.get('kind') != 'production': continue
    paper = x509.load_der_x509_certificate(bytes.fromhex(r['derHex'])); key = paper.public_key()
    if not isinstance(key, ec.EllipticCurvePublicKey) or key.curve.name != 'secp256r1': continue
    mark = paper.extensions.get_extension_for_class(x509.SubjectKeyIdentifier).value.digest
    out.append(mark.hex() + ' ' + key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)[1:].hex())
out = sorted(set(out)); n = len(out)
names = {v['vendorId']: ' '.join(v['vendorName'].split()) for v in json.load(open(os.path.join(data, 'vendors.json'))) if v.get('vendorName')}
out += [f'{i} {names[i]}' for i in sorted(names)]
open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'page/makers.txt'), 'w').write('\n'.join(out) + '\n')
print(n, 'authorities,', len(names), 'makers')
