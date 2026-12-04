# Bibliothèques hébergées avec le site

Ces copies, identiques aux paquets npm officiels, sont servies par le site lui-même : il n'y a aucune dépendance à un CDN externe, et la politique de sécurité (CSP) n'autorise que les scripts du site.

| Fichier | Paquet npm | Licence |
|---|---|---|
| `jszip.min.js` | jszip 3.10.1 | MIT ou GPLv3 (`LICENSE-jszip.md`) |
| `pdf.min.js`, `pdf.worker.min.js` | pdfjs-dist 3.11.174 | Apache-2.0 (`LICENSE-pdfjs.txt`) |
| `jspdf.umd.min.js` | jspdf 2.5.1 | MIT (`LICENSE-jspdf.txt`) |

Empreintes SHA-384 (à recalculer avec `openssl dgst -sha384 -binary fichier | openssl base64 -A`) :
- `jspdf.umd.min.js` : `sha384-JcnsjUPPylna1s1fvi1u12X5qjY5OL56iySh75FdtrwhO/SWXgMjoVqcKyIIWOLk`
- `jszip.min.js` : `sha384-+mbV2IY1Zk/X1p/nWllGySJSUN8uMs+gUAN10Or95UBH0fpj6GfKgPmgC5EXieXG`
- `pdf.min.js` : `sha384-/1qUCSGwTur9vjf/z9lmu/eCUYbpOTgSjmpbMQZ1/CtX2v/WcAIKqRv+U1DUCG6e`
- `pdf.worker.min.js` : `sha384-SnzOobpRMLXZ52iJvZm/C0fYw0OQemTXzTjIsdsfMcrCtCEe9qgzxTd3RSklO5x2`
