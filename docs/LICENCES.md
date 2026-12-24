# Licences des composants

> Page écrite par `python scripts/generer_docs.py` à partir du code. Ne la modifiez pas à la main.

Tous les composants sont libres et gratuits. Les textes complets des licences redistribuées avec l'interface sont dans `web/dist/licences-tiers.txt`.

## Python, à l'exécution

| Paquet | Version | Licence | Projet |
|---|---|---|---|
| annotated-doc | 0.0.7 | MIT | https://github.com/fastapi/annotated-doc |
| annotated-types | 0.8.0 | MIT | https://github.com/annotated-types/annotated-types |
| anyio | 4.16.0 | MIT | https://anyio.readthedocs.io/en/latest/ |
| certifi | 2026.11.20 | Mozilla Public License 2.0 (MPL 2.0) | https://github.com/certifi/python-certifi |
| click | 8.5.1 | BSD-3-Clause | https://click.palletsprojects.com/page/changes/ |
| colorama | 0.4.6 | BSD-3-Clause | https://pypi.org/project/colorama/ |
| defusedxml | 0.7.1 | Python Software Foundation License | https://github.com/tiran/defusedxml |
| duckdb | 2.0.1 | MIT License | https://duckdb.org/docs/stable/clients/python/overview |
| fastapi | 0.168.4 | MIT | https://github.com/fastapi/fastapi |
| h11 | 0.16.0 | MIT License | https://github.com/python-hyper/h11 |
| httpcore | 1.0.9 | BSD-3-Clause | https://www.encode.io/httpcore |
| httpx | 0.29.0 | BSD-3-Clause | https://github.com/encode/httpx/blob/master/CHANGELOG.md |
| idna | 3.22 | BSD-3-Clause | https://github.com/kjd/idna/blob/master/HISTORY.md |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | https://numpy.org |
| opentelemetry-api | 1.46.2 | Apache-2.0 | https://github.com/open-telemetry/opentelemetry-python/tree/main/opentelemetry-api |
| psutil | 7.2.2 | BSD-3-Clause | https://github.com/giampaolo/psutil |
| pyarrow | 27.0.0 | Apache-2.0 | https://arrow.apache.org/ |
| pydantic | 2.14.4 | MIT | https://github.com/pydantic/pydantic |
| pydantic_core | 2.50.5 | MIT | https://github.com/pydantic/pydantic |
| python-multipart | 0.0.37 | Apache-2.0 | https://github.com/Kludex/python-multipart |
| starlette | 1.11.2 | BSD-3-Clause | https://github.com/Kludex/starlette |
| typing-inspection | 0.4.5 | MIT | https://github.com/pydantic/typing-inspection |
| typing_extensions | 4.16.0 | PSF-2.0 | https://github.com/python/typing_extensions/issues |
| tzdata | 2026.6 | Apache-2.0 | https://github.com/python/tzdata |
| uvicorn | 0.58.0 | BSD-3-Clause | https://github.com/Kludex/uvicorn/releases |
| websockets | 17.4 | BSD-3-Clause | https://github.com/python-websockets/websockets |

## Python, pour les tests seulement

| Paquet | Version | Licence | Projet |
|---|---|---|---|
| execnet | 2.1.2 | MIT | https://execnet.readthedocs.io/en/latest/ |
| iniconfig | 2.3.1 | MIT | https://github.com/pytest-dev/iniconfig |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | https://packaging.pypa.io/ |
| pluggy | 1.7.0 | MIT License | https://github.com/pytest-dev/pluggy |
| Pygments | 2.21.1 | BSD-2-Clause | https://pygments.org |
| pytest | 9.2.0 | MIT | https://docs.pytest.org/en/stable/changelog.html |
| pytest-xdist | 3.9.0 | MIT | https://github.com/pytest-dev/pytest-xdist |

## Interface, distribuée dans `web/dist`

| Paquet | Version | Licence |
|---|---|---|
| @fontsource/ibm-plex-mono | 5.3.2 | OFL-1.1 |
| @fontsource/ibm-plex-sans | 5.3.1 | OFL-1.1 |
| @fontsource/ibm-plex-sans-condensed | 5.3.1 | OFL-1.1 |
| react | 19.3.1 | MIT |
| react-dom | 19.3.1 | MIT |
| scheduler | 0.28.0 | MIT |

## Outils de construction de l'interface (47 paquets, non distribués)

Nécessaires seulement pour reconstruire l'interface avec Node.js. Répartition par licence :

- MIT : 31 paquets, dont @oxc-project/types, @rolldown/binding-android-arm-eabi, @rolldown/binding-android-arm64, @rolldown/binding-darwin-arm64
- MPL-2.0 : 12 paquets, dont lightningcss, lightningcss-android-arm64, lightningcss-darwin-arm64, lightningcss-darwin-x64
- Apache-2.0 : 2 paquets, dont detect-libc, typescript
- ISC : 1 paquet, picocolors
- BSD-3-Clause : 1 paquet, source-map-js

## Polices

IBM Plex Sans, IBM Plex Sans Condensed et IBM Plex Mono, © IBM Corp., licence SIL Open Font License 1.1. Fichiers servis localement, sans CDN.

## Données d'exemple

Toutes les données de `samples/` et de la démo sont fictives, produites par MACROFLOW. Les exemples de décodage de `tests/exemples/` reproduisent la forme des fichiers publics avec des valeurs inventées.
