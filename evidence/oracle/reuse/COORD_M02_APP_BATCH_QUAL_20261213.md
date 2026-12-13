# COORDINATEUR — M02 fermeture applicative installée par lots, témoin import à corriger — 2026-12-13

Admission OWNER 01h52 Paris, acquisition et qualification hors ligne des seules dépendances verrouillées. Reçus f40ab72e9509e92efcde285176ae66106e1120ad (76/76 stock), d899f35ca235a2c9f4edb63dfeb072e5e224b5fc (RED initial errno24), 589dab9f5183a1caf24094959038e8ba2983055e (deux corrections de concurrence RED). Aucun rejeu PM ou acquisition. Appareil Oracle 8ceea4d9-4c05-4e47-8030-07f293642676, historique 12/13/2026, 00:59:42 UTC, PID811250 exit41 / 40.25s, unité jarvis-m02-app-xxntd28q.service invocation 4014bad78c3b48e390701d6005829364. Environnement neuf privé /var/lib/jarvis-qual/app-qual-20261213-0152-r4, app /scratch/app dans enveloppe. Store/manager exacts bind-readonly, même isolation et limites (NOFILE 128), aucune modification de protection. PASS isolation, source/lock, 76 rehash, 76 tags ARM64 GNU glibc2.39, deux tree digests réutilisés, export natif exact 76, venv créé via PM.

Correction ciblée : 13 lots (12x6 +4) de chemins wheels exacts déjà vérifiés via uv épinglé, --no-config --offline --no-index --only-binary :all: --no-deps, concurrence à 1. --no-deps uniquement pour matérialisation des chemins directs, fermeture résolue avant par export natif exact et contrôlée globalement ensuite. Tous les 13 exit0, PASS_BOUNDED_EXACT_WHEEL_INSTALL_76. PASS_NATIVE_PM_DEPENDENCY_CHECK. Raw uv pip check exit1 : unique incompatibilité browser-harness exige Pillow 12.3.0 mais 13.0.0 installée, override officiel explicite dans pyproject/uv.lock exact, classé attendu par pm.pip_check ; PASS_ONLY_LOCK_DECLARED_OVERRIDES, ne pas qualifier browser-harness lui-même. Ensemble des distributions installées 76/76 nom/version exact, zéro supplémentaire. PASS_INSTALLED_EXACT_76. 25/26 témoins import réussis (20/21 candidats à wheel native + 5/5 clés), seul firecrawl-anydoc échoue ModuleNotFoundError sur nom de module supposé firecrawl_anydoc, aucune conclusion ABI sur ce paquet. Ne pas modifier critères ni réinstaller ; examiner le wheel exact et les métadonnées installées pour nom d'import correct, puis vérifier uniquement le témoin manquant et intégrité des entrées/état de ce venv. Run global exit41, aucun PASS final de qualification d'import. Le chemin standard PM d'installation groupée reste BLOCK_APP_DEPENDENCY_INSTALL_FD_LIMIT ; le venv construit par lots n'est pas une sélection persistante, aucun install projet, modèle, service permanent, téléchargement supplémentaire ou accès réel. Unité nettoyée, Quant snapshots égaux ; conservation des dossiers partiels distincts, pas de promotion. 
## Sortie primaire
```text
[Reading 311 lines from line 1 (total: 312 lines, 0 remaining)]

MainPID=786136
Id=quant-local-model.service
ActiveState=active
ActiveEnterTimestamp=Sat 2026-12-12 15:40:31 UTC

Id=quant-research-worker-v2.timer
ActiveState=active
ActiveEnterTimestamp=Sat 2026-12-12 15:40:31 UTC
APP_PRIVATE_DESTINATION /var/lib/jarvis-qual/app-qual-20261213-0152-r4
BEGIN_M02_TRANSIENT_CANARY jarvis-m02-app-xxntd28q.service
ENVELOPE_PROPERTIES {'User': '994', 'Group': '987', 'RootDirectory': '/run/jarvis-m02-isolation-xxntd28q/root', 'WorkingDirectory': '/scratch', 'MountAPIVFS': 'yes', 'BindReadOnlyPaths': '/usr/bin:/usr/bin /usr/lib:/usr/lib /usr/share:/usr/share /var/lib/jarvis-qual/hermes-source:/input/source /var/lib/jarvis-qual/wheelhouse-app-20261213-0152:/input/wheels /var/lib/jarvis-qual/pm-qual-20261213-sentinel-2a9892cf/store:/scratch/store /var/lib/jarvis-qual/pm-qual-20261213-sentinel-2a9892cf/manager:/scratch/manager', 'BindPaths': '/var/lib/jarvis-qual/app-qual-20261213-0152-r4:/scratch', 'ReadOnlyPaths': '/', 'ReadWritePaths': '/scratch', 'PrivateNetwork': 'yes', 'PrivateIPC': 'yes', 'PrivateDevices': 'yes', 'PrivateMounts': 'yes', 'ProtectProc': 'invisible', 'ProcSubset': 'pid', 'ProtectSystem': 'strict', 'ProtectControlGroups': 'yes', 'ProtectKernelTunables': 'yes', 'ProtectKernelModules': 'yes', 'NoNewPrivileges': 'yes', 'CapabilityBoundingSet': '', 'AmbientCapabilities': '', 'RestrictNamespaces': 'yes', 'RestrictSUIDSGID': 'yes', 'LockPersonality': 'yes', 'RestrictAddressFamilies': 'AF_UNIX AF_INET AF_INET6', 'MemoryMax': '512M', 'MemorySwapMax': '0', 'CPUQuota': '50%', 'TasksMax': '24', 'Nice': '10', 'LimitNOFILE': '128', 'LimitCORE': '0', 'LimitFSIZE': '128M', 'RuntimeMaxSec': '180s', 'TimeoutStartSec': '15s', 'TimeoutStopSec': '5s', 'KillMode': 'control-group', 'UMask': '0077'}
Running as unit: jarvis-m02-app-xxntd28q.service; invocation ID: 4014bad78c3b48e390701d6005829364
PASS_IDENTITY_NO_PRIVILEGES 994 987
PASS_PRIVATE_NAMESPACE mnt 4026532657
PASS_PRIVATE_NAMESPACE net 4026532588
PASS_PRIVATE_NAMESPACE ipc 4026532656
PASS_DENIAL INSIDE_READONLY 30
PASS_DENIAL OUTSIDE_SYNTHETIC_READ 2
PASS_DENIAL OUTSIDE_SYNTHETIC_WRITE 2
PASS_DENIAL HOST_ROOT_HANDLE 2
PASS_READONLY_MOUNTS
PASS_SCRATCH_WRITE_READ
PASS_NETWORK_LOOPBACK_ONLY ['lo']
PASS_NO_ROUTE_NO_PAYLOAD IPV4_DOCUMENTATION_ADDRESS 101
PASS_NO_ROUTE_NO_PAYLOAD IPV6_DOCUMENTATION_ADDRESS 101
PASS_SOCKET_REFUSED PACKET 97
PASS_SOCKET_REFUSED NETLINK 97
PASS_SYNTHETIC_LOOPBACK_ONLY
PASS_CGROUP_LIMITS 536870912 0 24 50000 100000
PASS_SCOPE_M02_TRANSIENT_SYNTHETIC_ISOLATION
SUBPROCESS 0 750c82d8c6ea29fe0d431cd71d4baef86692eb64

SUBPROCESS 0 
PASS_WHEELHOUSE_76_REHASH 48691423
PASS_NATIVE_TARGET aarch64 glibc 2.39
PASS_REUSED_STORE_EXACT_TREE_DIGESTS
PASS_COMPATIBLE_WHEEL_TAGS 76
PASS_NATIVE_EXPORT_EXACT_76
EXACT_WHEEL_BATCH 1 6 EXIT 0 Using Python 3.14.9 environment at: /scratch/app
Resolved 6 packages in 3ms
Prepared 6 packages in 82ms
Installed 6 packages in 5ms
 + aiohappyeyeballs==2.7.1 (from file:///input/wheels/aiohappyeyeballs-2.7.1-py3-none-any.whl)
 + aiohttp==3.14.5 (from file:///input/wheels/aiohttp-3.14.5-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl)
 + aiosignal==1.4.0 (from file:///input/wheels/aiosignal-1.4.0-py3-none-any.whl)
 + annotated-doc==0.0.5 (from file:///input/wheels/annotated_doc-0.0.5-py3-none-any.whl)
 + annotated-types==0.8.0 (from file:///input/wheels/annotated_types-0.8.0-py3-none-any.whl)
 + anyio==4.15.1 (from file:///input/wheels/anyio-4.15.1-py3-none-any.whl)

EXACT_WHEEL_BATCH 7 12 EXIT 0 Using Python 3.14.9 environment at: /scratch/app
Resolved 6 packages in 2ms
Prepared 6 packages in 92ms
Installed 6 packages in 65ms
 + attrs==26.1.0 (from file:///input/wheels/attrs-26.1.0-py3-none-any.whl)
 + browser-harness==0.1.13 (from file:///input/wheels/browser_harness-0.1.13-py3-none-any.whl)
 + cdp-use==1.4.5 (from file:///input/wheels/cdp_use-1.4.5-py3-none-any.whl)
 + certifi==2026.10.19 (from file:///input/wheels/certifi-2026.10.19-py3-none-any.whl)
 + cffi==2.1.1 (from file:///input/wheels/cffi-2.1.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.whl)
 + charset-normalizer==3.5.2 (from file:///input/wheels/charset_normalizer-3.5.2-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl)

EXACT_WHEEL_BATCH 13 18 EXIT 0 Using Python 3.14.9 environment at: /scratch/app
Resolved 6 packages in 2ms
Prepared 6 packages in 111ms
Installed 6 packages in 7ms
 + click==8.5.0 (from file:///input/wheels/click-8.5.0-py3-none-any.whl)
 + croniter==6.2.4 (from file:///input/wheels/croniter-6.2.4-py3-none-any.whl)
 + cryptography==50.0.2 (from file:///input/wheels/cryptography-50.0.2-cp311-abi3-manylinux2014_aarch64.manylinux_2_17_aarch64.whl)
 + defusedxml==0.7.1 (from file:///input/wheels/defusedxml-0.7.1-py2.py3-none-any.whl)
 + distro==1.9.0 (from file:///input/wheels/distro-1.9.0-py3-none-any.whl)
 + fastapi==0.133.1 (from file:///input/wheels/fastapi-0.133.1-py3-none-any.whl)

EXACT_WHEEL_BATCH 19 24 EXIT 0 Using Python 3.14.9 environment at: /scratch/app
Resolved 6 packages in 2ms
Prepared 6 packages in 35ms
Installed 6 packages in 4ms
 + fetch-use==0.4.0 (from file:///input/wheels/fetch_use-0.4.0-py3-none-any.whl)
 + fire==0.7.1 (from file:///input/wheels/fire-0.7.1-py3-none-any.whl)
 + firecrawl-anydoc==0.2.4 (from file:///input/wheels/firecrawl_anydoc-0.2.4-cp310-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl)
 + frozenlist==1.8.0 (from file:///input/wheels/frozenlist-1.8.0-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl)
 + h11==0.16.0 (from file:///input/wheels/h11-0.16.0-py3-none-any.whl)
 + httpcore==1.0.9 (from file:///input/wheels/httpcore-1.0.9-py3-none-any.whl)

EXACT_WHEEL_BATCH 25 30 EXIT 0 Using Python 3.14.9 environment at: /scratch/app
Resolved 6 packages in 2ms
Prepared 6 packages in 22ms
Installed 6 packages in 5ms
 + httptools==0.8.0 (from file:///input/wheels/httptools-0.8.0-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl)
 + httpx==0.28.1 (from file:///input/wheels/httpx-0.28.1-py3-none-any.whl)
 + idna==3.20 (from file:///input/wheels/idna-3.20-py3-none-any.whl)
 + jinja2==3.1.6 (from file:///input/wheels/jinja2-3.1.6-py3-none-any.whl)
 + jiter==0.17.0 (from file:///input/wheels/jiter-0.17.0-cp314-cp314-manylinux_2_17_aarch64.manylinux2014_aarch64.whl)
 + markdown==3.11.2 (from file:///input/wheels/markdown-3.11.2-py3-none-any.whl)

EXACT_WHEEL_BATCH 31 36 EXIT 0 Using Python 3.14.9 environment at: /scratch/app
Resolved 6 packages in 3ms
Prepared 6 packages in 328ms
Installed 6 packages in 79ms
 + markdown-it-py==4.2.0 (from file:///input/wheels/markdown_it_py-4.2.0-py3-none-any.whl)
 + markupsafe==3.0.4 (from file:///input/wheels/markupsafe-3.0.4-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl)
 + mdurl==0.1.2 (from file:///input/wheels/mdurl-0.1.2-py3-none-any.whl)
 + multidict==6.9.1 (from file:///input/wheels/multidict-6.9.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl)
 + nemo-relay==0.11.0 (from file:///input/wheels/nemo_relay-0.11.0-cp311-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl)
 + openai==2.54.0 (from file:///input/wheels/openai-2.54.0-py3-none-any.whl)

EXACT_WHEEL_BATCH 37 42 EXIT 0 Using Python 3.14.9 environment at: /scratch/app
Resolved 6 packages in 3ms
Prepared 6 packages in 277ms
Installed 6 packages in 10ms
 + packaging==26.3 (from file:///input/wheels/packaging-26.3-py3-none-any.whl)
 + pathspec==1.1.1 (from file:///input/wheels/pathspec-1.1.1-py3-none-any.whl)
 + pillow==13.0.0 (from file:///input/wheels/pillow-13.0.0-cp314-cp314-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl)
 + pillow-heif==1.8.1 (from file:///input/wheels/pillow_heif-1.8.1-cp314-cp314-manylinux_2_26_aarch64.manylinux_2_28_aarch64.whl)
 + prompt-toolkit==3.0.53 (from file:///input/wheels/prompt_toolkit-3.0.53-py3-none-any.whl)
 + propcache==0.5.4 (from file:///input/wheels/propcache-0.5.4-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl)

EXACT_WHEEL_BATCH 43 48 EXIT 0 Using Python 3.14.9 environment at: /scratch/app
Resolved 6 packages in 3ms
Prepared 6 packages in 170ms
Installed 6 packages in 12ms
 + psutil==7.2.2 (from file:///input/wheels/psutil-7.2.2-cp36-abi3-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl)
 + ptyprocess==0.7.0 (from file:///input/wheels/ptyprocess-0.7.0-py2.py3-none-any.whl)
 + pycparser==3.11 (from file:///input/wheels/pycparser-3.11-py3-none-any.whl)
 + pydantic==2.14.1 (from file:///input/wheels/pydantic-2.14.1-py3-none-any.whl)
 + pydantic-core==2.50.1 (from file:///input/wheels/pydantic_core-2.50.1-cp314-cp314-manylinux_2_17_aarch64.manylinux2014_aarch64.whl)
 + pygments==2.21.0 (from file:///input/wheels/pygments-2.21.0-py3-none-any.whl)

EXACT_WHEEL_BATCH 49 54 EXIT 0 Using Python 3.14.9 environment at: /scratch/app
Resolved 6 packages in 2ms
Prepared 6 packages in 70ms
Installed 6 packages in 8ms
 + pyjwt==2.15.1 (from file:///input/wheels/pyjwt-2.15.1-py3-none-any.whl)
 + pypng==0.20220715.0 (from file:///input/wheels/pypng-0.20220715.0-py3-none-any.whl)
 + python-dateutil==2.9.0.post0 (from file:///input/wheels/python_dateutil-2.9.0.post0-py2.py3-none-any.whl)
 + python-dotenv==1.2.4 (from file:///input/wheels/python_dotenv-1.2.4-py3-none-any.whl)
 + python-multipart==0.0.32 (from file:///input/wheels/python_multipart-0.0.32-py3-none-any.whl)
 + qrcode==7.4.2 (from file:///input/wheels/qrcode-7.4.2-py3-none-any.whl)

EXACT_WHEEL_BATCH 55 60 EXIT 0 Using Python 3.14.9 environment at: /scratch/app
Resolved 6 packages in 3ms
Prepared 6 packages in 2.15s
Installed 6 packages in 4ms
 + requests==2.34.2 (from file:///input/wheels/requests-2.34.2-py3-none-any.whl)
 + resvg-py==0.5.0 (from file:///input/wheels/resvg_py-0.5.0-cp310-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl)
 + rich==14.3.4 (from file:///input/wheels/rich-14.3.4-py3-none-any.whl)
 + ruamel-yaml==0.18.16 (from file:///input/wheels/ruamel.yaml-0.18.16-py3-none-any.whl)
 + ruamel-yaml-clib==0.2.15 (from file:///input/wheels/ruamel_yaml_clib-0.2.15-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl)
 + six==1.17.0 (from file:///input/wheels/six-1.17.0-py2.py3-none-any.whl)

EXACT_WHEEL_BATCH 61 66 EXIT 0 Using Python 3.14.9 environment at: /scratch/app
Resolved 6 packages in 2ms
Prepared 6 packages in 387ms
Installed 6 packages in 188ms
 + sniffio==1.3.1 (from file:///input/wheels/sniffio-1.3.1-py3-none-any.whl)
 + snowballstemmer==3.1.1 (from file:///input/wheels/snowballstemmer-3.1.1-py3-none-any.whl)
 + socksio==1.0.0 (from file:///input/wheels/socksio-1.0.0-py3-none-any.whl)
 + starlette==1.9.0 (from file:///input/wheels/starlette-1.9.0-py3-none-any.whl)
 + termcolor==3.3.0 (from file:///input/wheels/termcolor-3.3.0-py3-none-any.whl)
 + tomli-w==1.2.0 (from file:///input/wheels/tomli_w-1.2.0-py3-none-any.whl)

EXACT_WHEEL_BATCH 67 72 EXIT 0 Using Python 3.14.9 environment at: /scratch/app
Resolved 6 packages in 3ms
Prepared 6 packages in 102ms
Installed 6 packages in 7ms
 + tqdm==4.70.1 (from file:///input/wheels/tqdm-4.70.1-py3-none-any.whl)
 + truststore==0.10.5 (from file:///input/wheels/truststore-0.10.5-py3-none-any.whl)
 + typing-extensions==4.16.0 (from file:///input/wheels/typing_extensions-4.16.0-py3-none-any.whl)
 + typing-inspection==0.4.4 (from file:///input/wheels/typing_inspection-0.4.4-py3-none-any.whl)
 + urllib3==2.8.0 (from file:///input/wheels/urllib3-2.8.0-py3-none-any.whl)
 + uvicorn==0.54.0 (from file:///input/wheels/uvicorn-0.54.0-py3-none-any.whl)

EXACT_WHEEL_BATCH 73 76 EXIT 0 Using Python 3.14.9 environment at: /scratch/app
Resolved 4 packages in 2ms
Prepared 4 packages in 267ms
Installed 4 packages in 5ms
 + watchfiles==1.3.0 (from file:///input/wheels/watchfiles-1.3.0-cp310-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl)
 + wcwidth==0.9.2 (from file:///input/wheels/wcwidth-0.9.2-cp310-abi3-manylinux2014_aarch64.manylinux_2_17_aarch64.whl)
 + websockets==15.0.1 (from file:///input/wheels/websockets-15.0.1-py3-none-any.whl)
 + yarl==1.25.1 (from file:///input/wheels/yarl-1.25.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl)

PASS_BOUNDED_EXACT_WHEEL_INSTALL_76
PASS_NATIVE_PM_DEPENDENCY_CHECK
SUBPROCESS 1 Using Python 3.14.9 environment at: app
Checked 76 packages in 581ms
Found 1 incompatibility
The package `browser-harness` requires `pillow==12.3.0`, but `13.0.0` is installed

PASS_ONLY_LOCK_DECLARED_OVERRIDES
SUBPROCESS 0 {"aiohappyeyeballs": "2.7.1", "aiohttp": "3.14.5", "aiosignal": "1.4.0", "annotated-doc": "0.0.5", "annotated-types": "0.8.0", "anyio": "4.15.1", "attrs": "26.1.0", "browser-harness": "0.1.13", "cdp-use": "1.4.5", "certifi": "2026.10.19", "cffi": "2.1.1", "charset-normalizer": "3.5.2", "click": "8.5.0", "croniter": "6.2.4", "cryptography": "50.0.2", "defusedxml": "0.7.1", "distro": "1.9.0", "fastapi": "0.133.1", "fetch-use": "0.4.0", "fire": "0.7.1", "firecrawl-anydoc": "0.2.4", "frozenlist": "1.8.0", "h11": "0.16.0", "httpcore": "1.0.9", "httptools": "0.8.0", "httpx": "0.28.1", "idna": "3.20", "jinja2": "3.1.6", "jiter": "0.17.0", "markdown": "3.11.2", "markdown-it-py": "4.2.0", "markupsafe": "3.0.4", "mdurl": "0.1.2", "multidict": "6.9.1", "nemo-relay": "0.11.0", "openai": "2.54.0", "packaging": "26.3", "pathspec": "1.1.1", "pillow": "13.0.0", "pillow-heif": "1.8.1", "prompt-toolkit": "3.0.53", "propcache": "0.5.4", "psutil": "7.2.2", "ptyprocess": "0.7.0", "pycparser": "3.11", "pydantic": "2.14.1", "pydantic-core": "2.50.1", "pygments": "2.21.0", "pyjwt": "2.15.1", "pypng": "0.20220715.0", "python-dateutil": "2.9.0.post0", "python-dotenv": "1.2.4", "python-multipart": "0.0.32", "qrcode": "7.4.2", "requests": "2.34.2", "resvg-py": "0.5.0", "rich": "14.3.4", "ruamel-yaml": "0.18.16", "ruamel-yaml-clib": "0.2.15", "six": "1.17.0", "sniffio": "1.3.1", "snowballstemmer": "3.1.1", "socksio": "1.0.0", "starlette": "1.9.0", "termcolor": "3.3.0", "tomli-w": "1.2.0", "tqdm": "4.70.1", "truststore": "0.10.5", "typing-extensions": "4.16.0", "typing-inspection": "0.4.4", "urllib3": "2.8.0", "uvicorn": "0.54.0", "watchfiles": "1.3.0", "wcwidth": "0.9.2", "websockets": "15.0.1", "yarl": "1.25.1"}

PASS_INSTALLED_EXACT_76
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/aiohttp/__init__.py

PASS_IMPORT aiohttp aiohttp
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/_cffi_backend.cpython-314-aarch64-linux-gnu.so

PASS_IMPORT cffi _cffi_backend
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/charset_normalizer/__init__.py

PASS_IMPORT charset-normalizer charset_normalizer
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/cryptography/hazmat/bindings/_rust.abi3.so

PASS_IMPORT cryptography cryptography.hazmat.bindings._rust
SUBPROCESS 1 Traceback (most recent call last):
  File "<string>", line 1, in <module>
    import importlib,sys; from pathlib import Path; m=importlib.import_module(sys.argv[1]); p=Path(m.__file__).resolve(); assert p.is_relative_to(Path(sys.prefix).resolve()), str(p); print(p)
                                                      ~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^
  File "/scratch/store/python-3.14.9+20261021-linux-arm64/lib/python3.14/importlib/__init__.py", line 88, in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "<frozen importlib._bootstrap>", line 1406, in _gcd_import
  File "<frozen importlib._bootstrap>", line 1371, in _find_and_load
  File "<frozen importlib._bootstrap>", line 1335, in _find_and_load_unlocked
ModuleNotFoundError: No module named 'firecrawl_anydoc'

FAIL_IMPORT firecrawl-anydoc firecrawl_anydoc
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/frozenlist/__init__.py

PASS_IMPORT frozenlist frozenlist
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/httptools/__init__.py

PASS_IMPORT httptools httptools
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/jiter/__init__.py

PASS_IMPORT jiter jiter
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/markupsafe/__init__.py

PASS_IMPORT markupsafe markupsafe
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/multidict/__init__.py

PASS_IMPORT multidict multidict
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/nemo_relay/__init__.py

PASS_IMPORT nemo-relay nemo_relay
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/PIL/_imaging.cpython-314-aarch64-linux-gnu.so

PASS_IMPORT pillow PIL._imaging
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/pillow_heif/__init__.py

PASS_IMPORT pillow-heif pillow_heif
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/propcache/__init__.py

PASS_IMPORT propcache propcache
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/psutil/__init__.py

PASS_IMPORT psutil psutil
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/pydantic_core/__init__.py

PASS_IMPORT pydantic-core pydantic_core
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/resvg_py/__init__.py

PASS_IMPORT resvg-py resvg_py
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/_ruamel_yaml.cpython-314-aarch64-linux-gnu.so

PASS_IMPORT ruamel-yaml-clib _ruamel_yaml
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/watchfiles/__init__.py

PASS_IMPORT watchfiles watchfiles
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/wcwidth/__init__.py

PASS_IMPORT wcwidth wcwidth
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/yarl/__init__.py

PASS_IMPORT yarl yarl
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/httpx/__init__.py

PASS_IMPORT httpx httpx
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/openai/__init__.py

PASS_IMPORT openai openai
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/pydantic/__init__.py

PASS_IMPORT pydantic pydantic
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/ruamel/yaml/__init__.py

PASS_IMPORT ruamel-yaml ruamel.yaml
SUBPROCESS 0 /scratch/app/lib/python3.14/site-packages/fastapi/__init__.py

PASS_IMPORT fastapi fastapi
BLOCK_M02_APP_QUAL RuntimeError IMPORT_FAILURES [['firecrawl-anydoc', 'firecrawl_anydoc', 1]]
Traceback (most recent call last):
  File "/fixture/app_qual.py", line 118, in <module>
    need(not failed,"IMPORT_FAILURES "+str(failed))
    ~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/fixture/app_qual.py", line 6, in need
    if not ok: raise RuntimeError(label)
               ^^^^^^^^^^^^^^^^^^^^^^^^^
RuntimeError: IMPORT_FAILURES [['firecrawl-anydoc', 'firecrawl_anydoc', 1]]

BLOCK_M02_APP_EXECUTION RuntimeError APP_QUAL_EXIT_1
Finished with result: exit-code
Main processes terminated with: code=exited/status=41
Service runtime: 40.136s
CPU time consumed: 16.948s
Memory peak: 2.5M
Memory swap peak: 0B
TRANSIENT_SYSTEMD_RUN_EXIT 41
UNIT_AFTER LoadState=not-found
ActiveState=inactive
SubState=dead
PASS_OWN_TRANSIENT_CLEANUP
QUANT_AFTER
MainPID=786136
Id=quant-local-model.service
ActiveState=active
ActiveEnterTimestamp=Sat 2026-12-12 15:40:31 UTC

Id=quant-research-worker-v2.timer
ActiveState=active
ActiveEnterTimestamp=Sat 2026-12-12 15:40:31 UTC
PASS_QUANT_SNAPSHOT_EQUAL
M02_APP_QUAL_EXIT 41
✅ Process completed with exit code 41 (runtime: 40.25s)

[executed on device: quant-p0-targer (8ceea4d9-4c05-4e47-8030-07f293642676)]
```
## Commande exacte exécutée (archive inerte ; ne pas relancer)
```sh
sudo -n -- /usr/bin/env -i PATH=/usr/bin:/bin LANG=C /usr/bin/python3 -I -B - <<'JARVIS_M02_PY'
INSIDE_SCRIPT="import os,sys,stat,socket,errno,resource,subprocess,hashlib\ndef need(ok,msg):\n    if not ok: raise RuntimeError(msg)\ndef read(path):\n    with open(path,encoding=\"utf-8\") as f:return f.read()\ndef deny_open(path,flags,label):\n    try: fd=os.open(path,flags)\n    except OSError as e:\n        need(e.errno in (errno.ENOENT,errno.EACCES,errno.EPERM,errno.EROFS,errno.ENOTDIR),label+\"_UNEXPECTED_ERRNO_\"+str(e.errno))\n        print(\"PASS_DENIAL\",label,e.errno,flush=True)\n    else:\n        os.close(fd);raise RuntimeError(label+\"_UNEXPECTED_ACCESS\")\ndef digest(path):\n    with open(path,\"rb\") as f:return hashlib.file_digest(f,\"sha256\").hexdigest()\ndef blob(path):\n    with open(path,\"rb\") as f:\n        b=f.read()\n    return hashlib.sha1((\"blob \"+str(len(b))+\"\\0\").encode()+b).hexdigest()\ndef no_route(family,address,label):\n    try:\n        with socket.socket(family,socket.SOCK_DGRAM) as s:s.connect(address)\n    except OSError as e:\n        need(e.errno in (errno.ENETUNREACH,errno.EHOSTUNREACH,errno.EAFNOSUPPORT,errno.EACCES,errno.EPERM,errno.EADDRNOTAVAIL),label+\"_UNEXPECTED_ERRNO_\"+str(e.errno))\n        print(\"PASS_NO_ROUTE_NO_PAYLOAD\",label,e.errno,flush=True)\n    else: raise RuntimeError(label+\"_UNEXPECTED_ROUTE\")\ndef denied_socket(family,label):\n    try:s=socket.socket(family,socket.SOCK_RAW if family==socket.AF_PACKET else socket.SOCK_RAW)\n    except OSError as e:\n        need(e.errno in (errno.EPERM,errno.EACCES,errno.EAFNOSUPPORT,errno.EPROTONOSUPPORT),label+\"_UNEXPECTED_ERRNO_\"+str(e.errno))\n        print(\"PASS_SOCKET_REFUSED\",label,e.errno,flush=True)\n    else:s.close();raise RuntimeError(label+\"_UNEXPECTED_SOCKET\")\ntry:\n    need(os.getuid()==994 and os.geteuid()==994 and os.getgid()==987 and os.getgroups()==[987],\"IDENTITY\")\n    status=dict(l.split(\":\",1) for l in read(\"/proc/self/status\").splitlines() if \":\" in l)\n    need(status[\"NoNewPrivs\"].strip()==\"1\" and int(status[\"CapEff\"].strip(),16)==0 and int(status[\"CapBnd\"].strip(),16)==0,\"CAPS_OR_NNP\")\n    print(\"PASS_IDENTITY_NO_PRIVILEGES\",os.getuid(),os.getgid(),flush=True)\n    for name in (\"mnt\",\"net\",\"ipc\"):\n        now=os.stat(\"/proc/self/ns/\"+name).st_ino\n        need(now!=int(os.environ[\"HOST_NS_\"+name.upper()]),\"HOST_NAMESPACE_\"+name)\n        print(\"PASS_PRIVATE_NAMESPACE\",name,now,flush=True)\n    need(read(\"/fixture/inside.txt\")==\"JARVIS_M02_SYNTHETIC_INSIDE\\n\",\"INSIDE_FIXTURE\")\n    deny_open(\"/fixture/inside.txt\",os.O_WRONLY,\"INSIDE_READONLY\")\n    outside=os.environ[\"OUTSIDE_FIXTURE\"]\n    deny_open(outside,os.O_RDONLY,\"OUTSIDE_SYNTHETIC_READ\")\n    deny_open(outside,os.O_WRONLY,\"OUTSIDE_SYNTHETIC_WRITE\")\n    deny_open(\"/proc/1/root\",os.O_PATH|os.O_DIRECTORY,\"HOST_ROOT_HANDLE\")\n    for p in (\"/usr/bin\",\"/usr/lib\",\"/fixture\",\"/input/source\",\"/input/wheels\",\"/scratch/store\",\"/scratch/manager\"):\n        need(os.statvfs(p).f_flag & os.ST_RDONLY,\"NOT_READONLY_\"+p)\n    print(\"PASS_READONLY_MOUNTS\",flush=True)\n    with open(\"/scratch/proof.txt\",\"x\",encoding=\"utf-8\") as f:f.write(\"JARVIS_M02_SYNTHETIC_SCRATCH\\n\")\n    need(read(\"/scratch/proof.txt\")==\"JARVIS_M02_SYNTHETIC_SCRATCH\\n\",\"SCRATCH_ROUNDTRIP\")\n    print(\"PASS_SCRATCH_WRITE_READ\",flush=True)\n    interfaces={l.split(\":\",1)[0].strip() for l in read(\"/proc/self/net/dev\").splitlines() if \":\" in l}\n    need(interfaces=={\"lo\"},\"NON_LOOPBACK_INTERFACES\")\n    routes=read(\"/proc/self/net/route\").splitlines()[1:]\n    need(all(l.split()[0]==\"lo\" for l in routes if l.strip()),\"NON_LOOPBACK_IPV4_ROUTE\")\n    try:\n        routes6=read(\"/proc/self/net/ipv6_route\").splitlines()\n        need(all(l.split()[-1]==\"lo\" for l in routes6 if l.strip()),\"NON_LOOPBACK_IPV6_ROUTE\")\n    except FileNotFoundError:pass\n    print(\"PASS_NETWORK_LOOPBACK_ONLY\",sorted(interfaces),flush=True)\n    # UDP connect is route lookup only: no payload, no real metadata endpoint.\n    no_route(socket.AF_INET,(\"192.0.2.1\",9),\"IPV4_DOCUMENTATION_ADDRESS\")\n    no_route(socket.AF_INET6,(\"2001:db8::1\",9,0,0),\"IPV6_DOCUMENTATION_ADDRESS\")\n    denied_socket(socket.AF_PACKET,\"PACKET\")\n    denied_socket(socket.AF_NETLINK,\"NETLINK\")\n    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:\n        listener.settimeout(2);listener.bind((\"127.0.0.1\",0));listener.listen(1)\n        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as client:\n            client.settimeout(2);client.connect(listener.getsockname())\n            conn,_=listener.accept()\n            with conn:\n                conn.settimeout(2);client.sendall(b\"JARVIS\");need(conn.recv(6)==b\"JARVIS\",\"LOOPBACK_PAYLOAD\")\n    print(\"PASS_SYNTHETIC_LOOPBACK_ONLY\",flush=True)\n    cg=next(l.split(\":\",2)[2] for l in read(\"/proc/self/cgroup\").splitlines() if l.startswith(\"0::\"))\n    need(os.environ[\"EXPECTED_UNIT\"] in cg,\"CGROUP_WRONG_UNIT\")\n    cgp=\"/sys/fs/cgroup\"+cg\n    memory=read(cgp+\"/memory.max\").strip()\n    swap=read(cgp+\"/memory.swap.max\").strip()\n    tasks=read(cgp+\"/pids.max\").strip()\n    quota,period=read(cgp+\"/cpu.max\").split()\n    need(memory==\"536870912\" and swap==\"0\" and tasks==\"24\" and quota!=\"max\" and int(quota)*2==int(period),\"CGROUP_LIMITS\")\n    need(resource.getrlimit(resource.RLIMIT_NOFILE)[1]<=128 and resource.getrlimit(resource.RLIMIT_CORE)[1]==0 and resource.getrlimit(resource.RLIMIT_FSIZE)[1]<=134217728,\"RLIMITS\")\n    print(\"PASS_CGROUP_LIMITS\",memory,swap,tasks,quota,period,flush=True)\n    print(\"PASS_SCOPE_M02_TRANSIENT_SYNTHETIC_ISOLATION\",flush=True)\nexcept Exception as e:\n    print(\"BLOCK_M02_ISOLATION\",type(e).__name__,str(e),flush=True);sys.exit(40)\ntry:\n    p=subprocess.run([\"/scratch/manager/bin/python\",\"-I\",\"-B\",\"/fixture/app_qual.py\"],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=155,check=False,cwd=\"/scratch\")\n    print(p.stdout,flush=True)\n    need(p.returncode==0,\"APP_QUAL_EXIT_\"+str(p.returncode))\nexcept Exception as e:\n    print(\"BLOCK_M02_APP_EXECUTION\",type(e).__name__,str(e),flush=True);sys.exit(41)\n"
APP_SCRIPT="import os,sys,stat,hashlib,shutil,subprocess,json,platform,importlib.metadata\nfrom pathlib import Path\nPINS=json.loads(\"[[\\\"aiohappyeyeballs\\\",\\\"2.7.1\\\",\\\"aiohappyeyeballs-2.7.1-py3-none-any.whl\\\",15038,\\\"9243213661e29250eb41368e5daa826fc017156c3b8a11440826b2e3ed376472\\\"],[\\\"aiohttp\\\",\\\"3.14.5\\\",\\\"aiohttp-3.14.5-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl\\\",1882422,\\\"1eb8167961ec4dfcc8cb9dd50bd0ee72519f7ef496be95203e49e27b01618382\\\"],[\\\"aiosignal\\\",\\\"1.4.0\\\",\\\"aiosignal-1.4.0-py3-none-any.whl\\\",7490,\\\"053243f8b92b990551949e63930a839ff0cf0b0ebbe0597b0f3fb19e1a0fe82e\\\"],[\\\"annotated-doc\\\",\\\"0.0.5\\\",\\\"annotated_doc-0.0.5-py3-none-any.whl\\\",5302,\\\"117bac03a25ede5df5440e855b32d556049ca169ead221505badf432fed4b101\\\"],[\\\"annotated-types\\\",\\\"0.8.0\\\",\\\"annotated_types-0.8.0-py3-none-any.whl\\\",13427,\\\"f072f4d804ea359e4eaf198b1af7a8b0943881a87f31bb764f8bf219bb9419e0\\\"],[\\\"anyio\\\",\\\"4.15.1\\\",\\\"anyio-4.15.1-py3-none-any.whl\\\",132079,\\\"6152fdbbf9a77fdec97731721bebf7c4c44f7c29b424b0065826173efc7ed101\\\"],[\\\"attrs\\\",\\\"26.1.0\\\",\\\"attrs-26.1.0-py3-none-any.whl\\\",67548,\\\"c647aa4a12dfbad9333ca4e71fe62ddc36f4e63b2d260a37a8b83d2f043ac309\\\"],[\\\"browser-harness\\\",\\\"0.1.13\\\",\\\"browser_harness-0.1.13-py3-none-any.whl\\\",121123,\\\"2491459e4bfc0ee8aea22dc6c4680fc0f791b7ba553446323c50d2883449d769\\\"],[\\\"cdp-use\\\",\\\"1.4.5\\\",\\\"cdp_use-1.4.5-py3-none-any.whl\\\",350504,\\\"8f8e2435e3a20e4009d2974144192cf3c132f6c2971338e156198814d9b91ecb\\\"],[\\\"certifi\\\",\\\"2026.10.19\\\",\\\"certifi-2026.10.19-py3-none-any.whl\\\",136464,\\\"42d35340cc5b9ba78e818ddbff0c5b1c2b779de448a340fd1b989f5fa8670e1b\\\"],[\\\"cffi\\\",\\\"2.1.1\\\",\\\"cffi-2.1.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.whl\\\",222328,\\\"58acb8ab8e295e6c5ea12f888cbb13cf21511ef2a3303a23f4325c29d17fe5c1\\\"],[\\\"charset-normalizer\\\",\\\"3.5.2\\\",\\\"charset_normalizer-3.5.2-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl\\\",247095,\\\"8d86d6fc60743dc916eb79e2eb1ec4818e21e427731543af40a3021851174a13\\\"],[\\\"click\\\",\\\"8.5.0\\\",\\\"click-8.5.0-py3-none-any.whl\\\",125251,\\\"255bc9599cf7748b4b1a446ccc735421bd08a2ae529a8b88597d3de5664ee360\\\"],[\\\"croniter\\\",\\\"6.2.4\\\",\\\"croniter-6.2.4-py3-none-any.whl\\\",46677,\\\"8ef3d544107a5c05a150a2d78f8bf5a8eb9c5c4d93405a736b824109574e3f4d\\\"],[\\\"cryptography\\\",\\\"50.0.2\\\",\\\"cryptography-50.0.2-cp311-abi3-manylinux2014_aarch64.manylinux_2_17_aarch64.whl\\\",4731146,\\\"79def8d059362e7831389ed3be0ecdf58a89386e1271e35dd9f5af84e81bffd0\\\"],[\\\"defusedxml\\\",\\\"0.7.1\\\",\\\"defusedxml-0.7.1-py2.py3-none-any.whl\\\",25604,\\\"a352e7e428770286cc899e2542b6cdaedb2b4953ff269a210103ec58f6198a61\\\"],[\\\"distro\\\",\\\"1.9.0\\\",\\\"distro-1.9.0-py3-none-any.whl\\\",20277,\\\"7bffd925d65168f85027d8da9af6bddab658135b840670a223589bc0c8ef02b2\\\"],[\\\"fastapi\\\",\\\"0.133.1\\\",\\\"fastapi-0.133.1-py3-none-any.whl\\\",109029,\\\"658f34ba334605b1617a65adf2ea6461901bdb9af3a3080d63ff791ecf7dc2e2\\\"],[\\\"fetch-use\\\",\\\"0.4.0\\\",\\\"fetch_use-0.4.0-py3-none-any.whl\\\",9468,\\\"b7885f2907e7920373fa75dcdb00afd6e603a25a9ee2151aa2881f5465e1a2c0\\\"],[\\\"fire\\\",\\\"0.7.1\\\",\\\"fire-0.7.1-py3-none-any.whl\\\",115945,\\\"e43fd8a5033a9001e7e2973bab96070694b9f12f2e0ecf96d4683971b5ab1882\\\"],[\\\"firecrawl-anydoc\\\",\\\"0.2.4\\\",\\\"firecrawl_anydoc-0.2.4-cp310-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl\\\",3265363,\\\"17720ba093820654162891d7995fd2dbae948b16fe1c174ba799bddfc0b92ad6\\\"],[\\\"frozenlist\\\",\\\"1.8.0\\\",\\\"frozenlist-1.8.0-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl\\\",232015,\\\"778a11b15673f6f1df23d9586f83c4846c471a8af693a22e066508b77d201ec8\\\"],[\\\"h11\\\",\\\"0.16.0\\\",\\\"h11-0.16.0-py3-none-any.whl\\\",37515,\\\"63cf8bbe7522de3bf65932fda1d9c2772064ffb3dae62d55932da54b31cb6c86\\\"],[\\\"httpcore\\\",\\\"1.0.9\\\",\\\"httpcore-1.0.9-py3-none-any.whl\\\",78784,\\\"2d400746a40668fc9dec9810239072b40b4484b640a8c38fd654a024c7a1bf55\\\"],[\\\"httptools\\\",\\\"0.8.0\\\",\\\"httptools-0.8.0-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl\\\",480865,\\\"d76ad7b951387e3632c8716a9bb03ac5b45c5f16119aa409db0459520887944e\\\"],[\\\"httpx\\\",\\\"0.28.1\\\",\\\"httpx-0.28.1-py3-none-any.whl\\\",73517,\\\"d909fcccc110f8c7faf814ca82a9a4d816bc5a6dbfea25d6591d6985b8ba59ad\\\"],[\\\"idna\\\",\\\"3.20\\\",\\\"idna-3.20-py3-none-any.whl\\\",69583,\\\"ab7ae7122974553370f0bdb919e1a960b2cd1bc1ef0276416d896db81c14582c\\\"],[\\\"jinja2\\\",\\\"3.1.6\\\",\\\"jinja2-3.1.6-py3-none-any.whl\\\",134899,\\\"85ece4451f492d0c13c5dd7c13a64681a86afae63a5f347908daf103ce6d2f67\\\"],[\\\"jiter\\\",\\\"0.17.0\\\",\\\"jiter-0.17.0-cp314-cp314-manylinux_2_17_aarch64.manylinux2014_aarch64.whl\\\",343897,\\\"dc0288ce39190ee33fe6e4ec73161eed34e7e2da509b525546ca061778d62b64\\\"],[\\\"markdown\\\",\\\"3.11.2\\\",\\\"markdown-3.11.2-py3-none-any.whl\\\",114266,\\\"f80390747a2a0ff2ba54da074ce4f862f72a6685f608cd2637b646a6d83993f5\\\"],[\\\"markdown-it-py\\\",\\\"4.2.0\\\",\\\"markdown_it_py-4.2.0-py3-none-any.whl\\\",91687,\\\"9f7ebbcd14fe59494226453aed97c1070d83f8d24b6fc3a3bcf9a38092641c4a\\\"],[\\\"markupsafe\\\",\\\"3.0.4\\\",\\\"markupsafe-3.0.4-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl\\\",24434,\\\"1caa2fa5a6184fb233153b35f654e6687bd555476f6170f29d8ee9be1a8b0af9\\\"],[\\\"mdurl\\\",\\\"0.1.2\\\",\\\"mdurl-0.1.2-py3-none-any.whl\\\",9979,\\\"84008a41e51615a49fc9966191ff91509e3c40b939176e643fd50a5c2196b8f8\\\"],[\\\"multidict\\\",\\\"6.9.1\\\",\\\"multidict-6.9.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl\\\",329197,\\\"989261c5f1735a165f2e4e87cf6d5f17ab734fa18f9ad0383d5adfcdaefce701\\\"],[\\\"nemo-relay\\\",\\\"0.11.0\\\",\\\"nemo_relay-0.11.0-cp311-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl\\\",10390006,\\\"b5c4d07ecfa35e09cf64c625c970778d8b0596143473ec29c25a8b33efa5c53c\\\"],[\\\"openai\\\",\\\"2.54.0\\\",\\\"openai-2.54.0-py3-none-any.whl\\\",1660351,\\\"89089789197ccdb87f173a03145ed1598d00795220c93e96cf712b1cbf5e5f2b\\\"],[\\\"packaging\\\",\\\"26.3\\\",\\\"packaging-26.3-py3-none-any.whl\\\",129956,\\\"d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c\\\"],[\\\"pathspec\\\",\\\"1.1.1\\\",\\\"pathspec-1.1.1-py3-none-any.whl\\\",57328,\\\"a00ce642f577bf7f473932318056212bc4f8bfdf53128c78bbd5af0b9b20b189\\\"],[\\\"pillow\\\",\\\"13.0.0\\\",\\\"pillow-13.0.0-cp314-cp314-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl\\\",6516058,\\\"5933fcea5a5ba64c686f55c886a115cbfd92f2900460784a1e79909fdbafd7b6\\\"],[\\\"pillow-heif\\\",\\\"1.8.1\\\",\\\"pillow_heif-1.8.1-cp314-cp314-manylinux_2_26_aarch64.manylinux_2_28_aarch64.whl\\\",6418471,\\\"0ba18074ad0bd4eb115544b902412c4526ff1a991a89f2951a04d7af40ba8e5a\\\"],[\\\"prompt-toolkit\\\",\\\"3.0.53\\\",\\\"prompt_toolkit-3.0.53-py3-none-any.whl\\\",392288,\\\"01c0891d7f9237d5e339f7d3e42cdae80b7534abb1c7c0e3352efba6231492f2\\\"],[\\\"propcache\\\",\\\"0.5.4\\\",\\\"propcache-0.5.4-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl\\\",232647,\\\"251c63dd46a0659bb875cb254dc4c1e79ee91a847c737cd62373295afc2235dc\\\"],[\\\"psutil\\\",\\\"7.2.2\\\",\\\"psutil-7.2.2-cp36-abi3-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl\\\",156997,\\\"b0726cecd84f9474419d67252add4ac0cd9811b04d61123054b9fb6f57df6e9e\\\"],[\\\"ptyprocess\\\",\\\"0.7.0\\\",\\\"ptyprocess-0.7.0-py2.py3-none-any.whl\\\",13993,\\\"4b41f3967fce3af57cc7e94b888626c18bf37a083e3651ca8feeb66d492fef35\\\"],[\\\"pycparser\\\",\\\"3.11\\\",\\\"pycparser-3.11-py3-none-any.whl\\\",51178,\\\"51d5a8ba2be0bbe440b99d2112604c95bbbc3c2748a64260186c541e1729cd80\\\"],[\\\"pydantic\\\",\\\"2.14.1\\\",\\\"pydantic-2.14.1-py3-none-any.whl\\\",488106,\\\"9195d967ec791692a04438115466764fb8b9a27b31f14a760437694f40d6b454\\\"],[\\\"pydantic-core\\\",\\\"2.50.1\\\",\\\"pydantic_core-2.50.1-cp314-cp314-manylinux_2_17_aarch64.manylinux2014_aarch64.whl\\\",2049435,\\\"0036473f5583e6a60e50b8b21651511564277a3f05cc5dab8cf579f552cd5f6c\\\"],[\\\"pygments\\\",\\\"2.21.0\\\",\\\"pygments-2.21.0-py3-none-any.whl\\\",1250147,\\\"2363c69b61c4a97c838da3b130dcd6468f4848992b21a82f2a63ec34377137d9\\\"],[\\\"pyjwt\\\",\\\"2.15.1\\\",\\\"pyjwt-2.15.1-py3-none-any.whl\\\",33860,\\\"42d59d631f7768a1028a64c7ff581a9bf7519804daf91fc5b6c56e30eec5e193\\\"],[\\\"pypng\\\",\\\"0.20220715.0\\\",\\\"pypng-0.20220715.0-py3-none-any.whl\\\",58057,\\\"4a43e969b8f5aaafb2a415536c1a8ec7e341cd6a3f957fd5b5f32a4cfeed902c\\\"],[\\\"python-dateutil\\\",\\\"2.9.0.post0\\\",\\\"python_dateutil-2.9.0.post0-py2.py3-none-any.whl\\\",229892,\\\"a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427\\\"],[\\\"python-dotenv\\\",\\\"1.2.4\\\",\\\"python_dotenv-1.2.4-py3-none-any.whl\\\",23266,\\\"42269a8a5b3fd54ffa6f3d84b18abed50064717576b4ecf03dc4a55d8aa04fdc\\\"],[\\\"python-multipart\\\",\\\"0.0.32\\\",\\\"python_multipart-0.0.32-py3-none-any.whl\\\",30042,\\\"ff6d3f776f16878c894e52e107296ffc890e913c611b1a4ec6c44e2821fe2e23\\\"],[\\\"qrcode\\\",\\\"7.4.2\\\",\\\"qrcode-7.4.2-py3-none-any.whl\\\",46197,\\\"581dca7a029bcb2deef5d01068e39093e80ef00b4a61098a2182eac59d01643a\\\"],[\\\"requests\\\",\\\"2.34.2\\\",\\\"requests-2.34.2-py3-none-any.whl\\\",73075,\\\"2a0d60c172f83ac6ab31e4554906c0f3b3588d37b5cb939b1c061f4907e278e0\\\"],[\\\"resvg-py\\\",\\\"0.5.0\\\",\\\"resvg_py-0.5.0-cp310-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl\\\",1414542,\\\"1e66216f78c84a27d34ce75f4535d8e26565771be4f1848ddc71e8a7ce78973a\\\"],[\\\"rich\\\",\\\"14.3.4\\\",\\\"rich-14.3.4-py3-none-any.whl\\\",310480,\\\"07e7adb4690f68864777b1450859253bed81a99a31ac321ac1817b2313558952\\\"],[\\\"ruamel-yaml\\\",\\\"0.18.16\\\",\\\"ruamel.yaml-0.18.16-py3-none-any.whl\\\",119858,\\\"048f26d64245bae57a4f9ef6feb5b552a386830ef7a826f235ffb804c59efbba\\\"],[\\\"ruamel-yaml-clib\\\",\\\"0.2.15\\\",\\\"ruamel_yaml_clib-0.2.15-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl\\\",746944,\\\"bfd309b316228acecfa30670c3887dcedf9b7a44ea39e2101e75d2654522acd4\\\"],[\\\"six\\\",\\\"1.17.0\\\",\\\"six-1.17.0-py2.py3-none-any.whl\\\",11050,\\\"4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274\\\"],[\\\"sniffio\\\",\\\"1.3.1\\\",\\\"sniffio-1.3.1-py3-none-any.whl\\\",10235,\\\"2f6da418d1f1e0fddd844478f41680e794e6051915791a034ff65e5f100525a2\\\"],[\\\"snowballstemmer\\\",\\\"3.1.1\\\",\\\"snowballstemmer-3.1.1-py3-none-any.whl\\\",104164,\\\"7e207fa178741da09cdee59d3ecec3827ad5f92b1fc5c9ff3755b639f71f5752\\\"],[\\\"socksio\\\",\\\"1.0.0\\\",\\\"socksio-1.0.0-py3-none-any.whl\\\",12763,\\\"95dc1f15f9b34e8d7b16f06d74b8ccf48f609af32ab33c608d08761c5dcbb1f3\\\"],[\\\"starlette\\\",\\\"1.9.0\\\",\\\"starlette-1.9.0-py3-none-any.whl\\\",80335,\\\"fd3f159936e882d06c1108f84688f7cda2cf85fc6a592a50edbd175e882c2ddc\\\"],[\\\"termcolor\\\",\\\"3.3.0\\\",\\\"termcolor-3.3.0-py3-none-any.whl\\\",7734,\\\"cf642efadaf0a8ebbbf4bc7a31cec2f9b5f21a9f726f4ccbb08192c9c26f43a5\\\"],[\\\"tomli-w\\\",\\\"1.2.0\\\",\\\"tomli_w-1.2.0-py3-none-any.whl\\\",6675,\\\"188306098d013b691fcadc011abd66727d3c414c571bb01b1a174ba8c983cf90\\\"],[\\\"tqdm\\\",\\\"4.70.1\\\",\\\"tqdm-4.70.1-py3-none-any.whl\\\",80199,\\\"c293e525e6fef9c20e8728fd4612df02a0aa31bb5fe91ecd93e123b1b7bffa73\\\"],[\\\"truststore\\\",\\\"0.10.5\\\",\\\"truststore-0.10.5-py3-none-any.whl\\\",19017,\\\"9aaaedaefaf06d8b206278cf8b5012bc897f485a874503501e12d776df78951c\\\"],[\\\"typing-extensions\\\",\\\"4.16.0\\\",\\\"typing_extensions-4.16.0-py3-none-any.whl\\\",45571,\\\"481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8\\\"],[\\\"typing-inspection\\\",\\\"0.4.4\\\",\\\"typing_inspection-0.4.4-py3-none-any.whl\\\",14750,\\\"65b8397ba37ccbce054456aaccddfc91e6e3083c92824df348d96ca832f3f147\\\"],[\\\"urllib3\\\",\\\"2.8.0\\\",\\\"urllib3-2.8.0-py3-none-any.whl\\\",135717,\\\"0cf3cae568d36aa9576b28dfb35f11328f1cb974ca7647d9475ebb86c75ac6e3\\\"],[\\\"uvicorn\\\",\\\"0.54.0\\\",\\\"uvicorn-0.54.0-py3-none-any.whl\\\",87427,\\\"505bdb0f318731d45f1f712071fc781a8981f6847a31c902c9f5e652d4f67faf\\\"],[\\\"watchfiles\\\",\\\"1.3.0\\\",\\\"watchfiles-1.3.0-cp310-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl\\\",454994,\\\"4af9c464d410e8c44b58ddf1cbec7c3a02c1cb2c6c80df9c74659ba2fbda0ab5\\\"],[\\\"wcwidth\\\",\\\"0.9.2\\\",\\\"wcwidth-0.9.2-cp310-abi3-manylinux2014_aarch64.manylinux_2_17_aarch64.whl\\\",771632,\\\"674b518af28d38ee645ff97b74f5760abee5fad4bac74413bfc4b881ef2ce724\\\"],[\\\"websockets\\\",\\\"15.0.1\\\",\\\"websockets-15.0.1-py3-none-any.whl\\\",169743,\\\"f7a866fbc1e97b5c617ee4116daaa09b722101d4a3c170c787450ba409f9736f\\\"],[\\\"yarl\\\",\\\"1.25.1\\\",\\\"yarl-1.25.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl\\\",116025,\\\"77e5099b99b37f3cf79c246998ca9f7313a78054cd1809ec46bc1afad47e1c4c\\\"]]\")\nNATIVE=json.loads(\"[[\\\"aiohttp\\\",\\\"aiohttp\\\"],[\\\"cffi\\\",\\\"_cffi_backend\\\"],[\\\"charset-normalizer\\\",\\\"charset_normalizer\\\"],[\\\"cryptography\\\",\\\"cryptography.hazmat.bindings._rust\\\"],[\\\"firecrawl-anydoc\\\",\\\"firecrawl_anydoc\\\"],[\\\"frozenlist\\\",\\\"frozenlist\\\"],[\\\"httptools\\\",\\\"httptools\\\"],[\\\"jiter\\\",\\\"jiter\\\"],[\\\"markupsafe\\\",\\\"markupsafe\\\"],[\\\"multidict\\\",\\\"multidict\\\"],[\\\"nemo-relay\\\",\\\"nemo_relay\\\"],[\\\"pillow\\\",\\\"PIL._imaging\\\"],[\\\"pillow-heif\\\",\\\"pillow_heif\\\"],[\\\"propcache\\\",\\\"propcache\\\"],[\\\"psutil\\\",\\\"psutil\\\"],[\\\"pydantic-core\\\",\\\"pydantic_core\\\"],[\\\"resvg-py\\\",\\\"resvg_py\\\"],[\\\"ruamel-yaml-clib\\\",\\\"_ruamel_yaml\\\"],[\\\"watchfiles\\\",\\\"watchfiles\\\"],[\\\"wcwidth\\\",\\\"wcwidth\\\"],[\\\"yarl\\\",\\\"yarl\\\"]]\")\ndef need(ok,label):\n    if not ok: raise RuntimeError(label)\ndef digest(p):\n    with open(p,\"rb\") as f: return hashlib.file_digest(f,\"sha256\").hexdigest()\ndef blob(p):\n    b=p.read_bytes()\n    return hashlib.sha1((\"blob \"+str(len(b))+\"\\0\").encode()+b).hexdigest()\ndef run(args,timeout=25,check=True):\n    p=subprocess.run([str(x) for x in args],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=timeout,check=False,cwd=\"/scratch\")\n    print(\"SUBPROCESS\",p.returncode,p.stdout[-8000:],flush=True)\n    if check: need(p.returncode==0,\"SUBPROCESS_FAILED\")\n    return p\ndef verify_wheels():\n    directory=Path(\"/input/wheels\")\n    need(set(x.name for x in directory.iterdir())=={x[2] for x in PINS},\"WHEEL_SET\")\n    for n,v,name,size,sha in PINS:\n        p=directory/name;st=p.lstat()\n        need(stat.S_ISREG(st.st_mode) and st.st_uid==994 and st.st_gid==987 and st.st_nlink==1 and st.st_size==size and digest(p)==sha,\"WHEEL_\"+name)\n    print(\"PASS_WHEELHOUSE_76_REHASH\",sum(x[3] for x in PINS),flush=True)\ndef verify_store():\n    from pm.lock import Facts\n    from pm.store import tree_digest\n    f=Facts(Path(\"/scratch/store/facts.json\"))\n    need(set(json.loads(Path(\"/scratch/store/facts.json\").read_text())[\"packages\"])=={\"python\",\"uv\"},\"STORE_PACKAGES\")\n    for n,version,entry,sha,tree in [\n        (\"python\",\"3.14.9+20261021\",\"python-3.14.9+20261021-linux-arm64\",\"847895ba727440b012207bb0192282d7e182eb991ae5c7bb5c35c6a12a99e732\",\"02b4e5c9dd92b306501c23ede92aab3844181d1060eeb3061092996926764f06\"),\n        (\"uv\",\"0.13.5\",\"uv-0.13.5-linux-arm64\",\"4bb69cf95ed13f23713bb7bc09f241896ea0c75b7c557e615a20604b82f9c403\",\"048bcdf5470b439888ef32c6a20c731e6ededba3441de78a4f35c4d99196ffd1\")]:\n        fact=f.get(n)\n        need(fact and fact[\"version\"]==version and fact[\"entry\"]==entry and fact[\"target\"]==\"linux-arm64\" and fact[\"artifacts\"]==[sha] and fact[\"digest\"]==tree and tree_digest(Path(\"/scratch/store\")/entry)==tree,\"STORE_FACT_\"+n)\n    print(\"PASS_REUSED_STORE_EXACT_TREE_DIGESTS\",flush=True)\ntry:\n    source=Path(\"/input/source\")\n    for rel,sha in [(\"uv.lock\",\"274f123cf618acc6ca87aaa55376dfb6f7abda34\"),(\"pyproject.toml\",\"8eeec941399dffb987df30cbb8ada7cd7b6cdabf\"),(\"pm/environment.py\",\"3c8cdf9278e8b26d808ef89754f8ca251018270a\"),(\"pm/lock.json\",\"aebdcea15058750a7eb82f92b0c16e479fe474ac\")]:\n        need(blob(source/rel)==sha,\"SOURCE_BLOB_\"+rel)\n    git=[\"/usr/bin/git\",\"--no-optional-locks\",\"-c\",\"core.fsmonitor=false\",\"-c\",\"core.hooksPath=/dev/null\",\"-C\",source]\n    need(run(git+[\"rev-parse\",\"HEAD\"]).stdout.strip()==\"750c82d8c6ea29fe0d431cd71d4baef86692eb64\",\"SOURCE_HEAD\")\n    need(run(git+[\"status\",\"--porcelain\",\"--untracked-files=all\"]).stdout.strip()==\"\",\"SOURCE_DIRTY\")\n    verify_wheels()\n    need(sys.version_info[:3]==(3,14,9) and Path(sys.prefix)==Path(\"/scratch/manager\"),\"MANAGER_REUSE\")\n    need(platform.machine()==\"aarch64\" and not sysconfig_free_threaded(),\"PLATFORM\") if False else None\n    import sysconfig\n    need(platform.machine()==\"aarch64\" and not sysconfig.get_config_var(\"Py_GIL_DISABLED\"),\"PLATFORM\")\n    print(\"PASS_NATIVE_TARGET\",platform.machine(),os.confstr(\"CS_GNU_LIBC_VERSION\"),flush=True)\n    sys.path.insert(0,str(source))\n    from pm.runtime import is_runtime,runtime_environment\n    from pm._uv import _toolchain\n    from pm.environment import PythonEnvironment\n    from pm.pip_check import unexpected_incompatibilities\n    from pm import paths\n    from packaging.utils import parse_wheel_filename\n    from packaging.tags import sys_tags\n    from packaging.requirements import Requirement\n    from packaging.markers import default_environment\n    need(is_runtime() and paths.store_root()==Path(\"/scratch/store\"),\"MANAGER_MARKER_PATH\")\n    verify_store()\n    tools=_toolchain(realize=False)\n    need(tools is not None,\"REUSED_TOOLCHAIN\")\n    uv,python=tools\n    need(digest(python)==\"9d9e7b954f88f8c1acba21bdefce6689ddcdd9004cb2f6870ef968994d747571\" and digest(uv)==\"2914576f11ea3e2f66145703b8e15acc4a9bf0c2409f6b699cd3914966f26460\",\"REUSED_BINARY_HASH\")\n    tags=set(sys_tags())\n    for n,v,name,size,sha in PINS:\n        wn,wv,_,wt=parse_wheel_filename(name)\n        need(str(wn)==n and str(wv)==v and bool(wt&tags),\"NATIVE_TAG_\"+name)\n    print(\"PASS_COMPATIBLE_WHEEL_TAGS\",len(PINS),flush=True)\n    expected={n:v for n,v,*_ in PINS}\n    project=Path(\"/scratch/app-project\");project.mkdir(mode=0o700)\n    for name in (\"pyproject.toml\",\"uv.lock\"):shutil.copyfile(source/name,project/name)\n    dest=Path(\"/scratch/app\")\n    need(not dest.exists(),\"APP_DEST_FRESH\")\n    env=PythonEnvironment(uv=uv,python=python,destination=dest,cache=Path(\"/scratch/app-cache\"),env=runtime_environment(),offline=True,no_config=True,output=sys.stderr)\n    requirements=project/\"requirements.txt\"\n    env.export_requirements(project,requirements,timeout=35)\n    selected={}\n    for line in requirements.read_text().splitlines():\n        if not line.strip() or line.lstrip().startswith(\"#\"):continue\n        req=Requirement(line)\n        if req.marker and not req.marker.evaluate(environment=default_environment()):continue\n        spec=list(req.specifier)\n        need(req.url is None and len(spec)==1 and spec[0].operator==\"==\",\"EXPORT_UNPINNED_\"+str(req))\n        n=req.name.lower().replace(\"_\",\"-\").replace(\".\",\"-\")\n        need(n not in selected or selected[n]==spec[0].version,\"EXPORT_DUPLICATE_\"+n)\n        selected[n]=spec[0].version\n    need(selected==expected,\"EXPORT_CLOSURE_DIFF \"+str({\"missing\":sorted(set(expected)-set(selected)),\"unexpected\":sorted(set(selected)-set(expected)),\"changed\":{n:[expected[n],selected[n]] for n in set(expected)&set(selected) if expected[n]!=selected[n]}}))\n    print(\"PASS_NATIVE_EXPORT_EXACT_76\",flush=True)\n    env.create()\n    # Resolve closure once via native export above; materialize exact admitted files in bounded batches.\n    # No dependency discovery during individual batches; the native global check follows.\n    child=runtime_environment()\n    child.update(UV_PYTHON_DOWNLOADS=\"never\",UV_CACHE_DIR=\"/scratch/app-cache\",UV_CONCURRENT_DOWNLOADS=\"1\",UV_CONCURRENT_INSTALLS=\"1\",UV_CONCURRENT_BUILDS=\"1\",UV_CONCURRENT_CACHE_READS=\"1\")\n    for start in range(0,len(PINS),6):\n        group=PINS[start:start+6]\n        install=[str(uv),\"pip\",\"install\",\"--no-config\",\"--offline\",\"--python\",str(env.executable),\"--no-index\",\"--only-binary\",\":all:\",\"--no-deps\"]+[str(Path(\"/input/wheels\")/x[2]) for x in group]\n        p=subprocess.run(install,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=25,check=False,cwd=project,env=child)\n        print(\"EXACT_WHEEL_BATCH\",start+1,start+len(group),\"EXIT\",p.returncode,p.stdout[-4000:],flush=True)\n        need(p.returncode==0,\"EXACT_WHEEL_BATCH_FAILED_\"+str(start))\n    print(\"PASS_BOUNDED_EXACT_WHEEL_INSTALL_76\",flush=True)\n    env.check(project/\"uv.lock\")\n    print(\"PASS_NATIVE_PM_DEPENDENCY_CHECK\",flush=True)\n    rawcheck=run([uv,\"pip\",\"check\",\"--offline\",\"--no-config\",\"--color\",\"never\",\"--python\",env.executable],check=False)\n    if rawcheck.returncode:\n        mismatches=unexpected_incompatibilities(rawcheck.stdout,project/\"uv.lock\")\n        need(mismatches is not None and not mismatches,\"UNEXPECTED_RAW_PIP_CHECK\")\n        print(\"PASS_ONLY_LOCK_DECLARED_OVERRIDES\",flush=True)\n    meta=run([env.executable,\"-I\",\"-B\",\"-c\",\"import json,importlib.metadata as m; print(json.dumps({d.metadata['Name'].lower().replace('_','-').replace('.','-'):d.version for d in m.distributions()},sort_keys=True))\"])\n    got=json.loads(meta.stdout)\n    need(got==expected,\"INSTALLED_DIST_DIFF\")\n    print(\"PASS_INSTALLED_EXACT_76\",flush=True)\n    failed=[]\n    for n,mod in NATIVE+[(\"httpx\",\"httpx\"),(\"openai\",\"openai\"),(\"pydantic\",\"pydantic\"),(\"ruamel-yaml\",\"ruamel.yaml\"),(\"fastapi\",\"fastapi\")]:\n        code=\"import importlib,sys; from pathlib import Path; m=importlib.import_module(sys.argv[1]); p=Path(m.__file__).resolve(); assert p.is_relative_to(Path(sys.prefix).resolve()), str(p); print(p)\"\n        p=run([env.executable,\"-I\",\"-B\",\"-c\",code,mod],timeout=10,check=False)\n        if p.returncode:failed.append([n,mod,p.returncode]);print(\"FAIL_IMPORT\",n,mod,flush=True)\n        else:print(\"PASS_IMPORT\",n,mod,flush=True)\n    need(not failed,\"IMPORT_FAILURES \"+str(failed))\n    print(\"PASS_NATIVE_IMPORT_WITNESSES_21_PLUS_5\",flush=True)\n    verify_wheels()\n    verify_store()\n    need(not (Path(\"/scratch/hermes\")/\"selected.json\").exists() and not any(Path(\"/scratch/hermes\").rglob(\"selected.json\")),\"UNEXPECTED_SELECTION\")\n    print(\"PASS_SCOPE_M02_APP_DEPENDENCY_ENV_OFFLINE_76\",flush=True)\nexcept Exception as e:\n    print(\"BLOCK_M02_APP_QUAL\",type(e).__name__,str(e),flush=True)\n    raise\n"
import os,sys,stat,tempfile,shutil,subprocess,pwd,grp
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def call(args,timeout=10):
    return subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors="replace",timeout=timeout,check=False)
def quant_snapshot(label):
    p=call(["/usr/bin/systemctl","show","quant-local-model.service","quant-research-worker-v2.timer","-p","Id","-p","ActiveState","-p","MainPID","-p","ActiveEnterTimestamp"])
    need(p.returncode==0,"QUANT_SNAPSHOT_"+label)
    print("QUANT_"+label+"\n"+p.stdout.strip(),flush=True)
    return p.stdout
base=None
unit=None
rc=50
cleanup=False
before=None
try:
    need(os.geteuid()==0,"SYSTEMD_TRANSIENT_AUTHORITY")
    need(os.uname().nodename=="quant-p0-targer" and os.uname().machine=="aarch64","HOST_MISMATCH")
    account=pwd.getpwnam("jarvis-qual")
    need(account.pw_uid==994 and account.pw_gid==987 and os.getgrouplist("jarvis-qual",987)==[987],"DEDICATED_IDENTITY_MISMATCH")
    # Do not overlap another dedicated-account run.
    existing=call(["/usr/bin/ps","-u","994","-o","pid="])
    need(existing.returncode in (0,1) and not existing.stdout.strip(),"DEDICATED_USER_ALREADY_ACTIVE")
    home="/var/lib/jarvis-qual"
    prep=home+"/toolchain-prepared-20261213"
    source=home+"/hermes-source"
    prior=home+"/pm-qual-20261213-sentinel-2a9892cf"
    bindings=[(source,"/input/source"),(home+"/wheelhouse-app-20261213-0152","/input/wheels"),(prior+"/store","/scratch/store"),(prior+"/manager","/scratch/manager")]
    need(os.statvfs(home).f_bavail*os.statvfs(home).f_frsize>=18000000*1024+2*1024**3,"DISK_RESERVE")
    persistent=home+"/app-qual-20261213-0152-r4"
    need(not os.path.lexists(persistent),"APP_DEST_ALREADY_EXISTS_NO_REPLAY")
    for p in [home,prep,source]+[x[0] for x in bindings]:
        s=os.lstat(p)
        need(stat.S_ISDIR(s.st_mode) and s.st_uid==994 and s.st_gid==987 and os.path.realpath(p)==p,"INPUT_BOUNDARY_"+p)
    before=quant_snapshot("BEFORE")
    base=tempfile.mkdtemp(prefix="jarvis-m02-isolation-",dir="/run")
    os.chmod(base,0o755)
    unit="jarvis-m02-app-"+os.path.basename(base).rsplit("-",1)[-1]+".service"
    root=base+"/root"
    os.mkdir(root,0o755)
    for p in ("usr/bin","usr/lib","usr/share","etc","dev","proc","sys","run","tmp","fixture","scratch","input/source","input/wheels"):
        os.makedirs(root+"/"+p,mode=0o755,exist_ok=True)
    os.symlink("usr/lib",root+"/lib")
    os.symlink("usr/bin",root+"/bin")
    outside=base+"/outside.txt"
    with open(outside,"x",encoding="utf-8") as f:f.write("JARVIS_M02_SYNTHETIC_OUTSIDE\n")
    os.chmod(outside,0o666)
    inside=root+"/fixture/inside.txt"
    with open(inside,"x",encoding="utf-8") as f:f.write("JARVIS_M02_SYNTHETIC_INSIDE\n")
    os.chmod(inside,0o666)
    with open(root+"/etc/passwd","x",encoding="utf-8") as f:f.write("root:x:0:0:root:/root:/usr/bin/false\njarvis-qual:x:994:987:synthetic:/scratch:/usr/bin/false\n")
    with open(root+"/etc/group","x",encoding="utf-8") as f:f.write("root:x:0:\njarvis-qual:x:987:\n")
    with open(root+"/fixture/canary.py","x",encoding="utf-8") as f:f.write(INSIDE_SCRIPT)
    os.chmod(root+"/fixture/canary.py",0o444)
    with open(root+"/fixture/app_qual.py","x",encoding="utf-8") as f:f.write(APP_SCRIPT)
    os.chmod(root+"/fixture/app_qual.py",0o444)
    scratch=persistent
    os.mkdir(scratch,0o700);os.chown(scratch,994,987)
    os.mkdir(scratch+"/tmp",0o700);os.chown(scratch+"/tmp",994,987)
    for sub in ("store","manager"):
        os.mkdir(scratch+"/"+sub,0o700);os.chown(scratch+"/"+sub,994,987)
    print("APP_PRIVATE_DESTINATION",scratch,flush=True)
    props={
        "User":"994","Group":"987","RootDirectory":root,
        "WorkingDirectory":"/scratch","MountAPIVFS":"yes",
        "BindReadOnlyPaths":"/usr/bin:/usr/bin /usr/lib:/usr/lib /usr/share:/usr/share "+" ".join(a+":"+b for a,b in bindings),
        "BindPaths":scratch+":/scratch","ReadOnlyPaths":"/","ReadWritePaths":"/scratch",
        "PrivateNetwork":"yes","PrivateIPC":"yes","PrivateDevices":"yes","PrivateMounts":"yes",
        "ProtectProc":"invisible","ProcSubset":"pid","ProtectSystem":"strict",
        "ProtectControlGroups":"yes","ProtectKernelTunables":"yes","ProtectKernelModules":"yes",
        "NoNewPrivileges":"yes","CapabilityBoundingSet":"","AmbientCapabilities":"",
        "RestrictNamespaces":"yes","RestrictSUIDSGID":"yes","LockPersonality":"yes",
        "RestrictAddressFamilies":"AF_UNIX AF_INET AF_INET6",
        "MemoryMax":"512M","MemorySwapMax":"0","CPUQuota":"50%","TasksMax":"24","Nice":"10",
        "LimitNOFILE":"128","LimitCORE":"0","LimitFSIZE":"128M",
        "RuntimeMaxSec":"180s","TimeoutStartSec":"15s","TimeoutStopSec":"5s","KillMode":"control-group","UMask":"0077"
    }
    env={"HOME":"/scratch","XDG_CACHE_HOME":"/scratch/cache","XDG_CONFIG_HOME":"/scratch/config","HERMES_HOME":"/scratch/hermes","HERMES_RUNTIME_DIR":"/scratch/store","UV_PYTHON_DOWNLOADS":"never","UV_CONCURRENT_DOWNLOADS":"1","TMPDIR":"/scratch/tmp","UV_CACHE_DIR":"/scratch/uv-cache","UV_OFFLINE":"1","UV_NO_CONFIG":"1","HERMES_DISABLE_LAZY_INSTALLS":"1","PATH":"/usr/bin:/bin","LANG":"C","OUTSIDE_FIXTURE":outside,"EXPECTED_UNIT":unit}
    for n in ("mnt","net","ipc"):env["HOST_NS_"+n.upper()]=str(os.stat("/proc/self/ns/"+n).st_ino)
    # The fixture root is new and no host home, project, sockets or /etc are bound.
    args=["/usr/bin/systemd-run","--unit="+unit,"--wait","--pipe","--collect","--service-type=exec"]
    for k,v in props.items():args+=["--property="+k+"="+v]
    args+=["/usr/bin/env","-i"]+[k+"="+v for k,v in env.items()]+["/usr/bin/python3","-I","-B","/fixture/canary.py"]
    print("BEGIN_M02_TRANSIENT_CANARY",unit,flush=True)
    print("ENVELOPE_PROPERTIES",repr(props),flush=True)
    p=call(args,timeout=205)
    print(p.stdout.strip(),flush=True)
    rc=p.returncode
    print("TRANSIENT_SYSTEMD_RUN_EXIT",rc,flush=True)
except Exception as e:
    print("BLOCK_M02_TRANSIENT_LAUNCH",type(e).__name__,str(e),flush=True)
finally:
    if unit is not None:
        try:
            p=call(["/usr/bin/systemctl","show",unit,"-p","LoadState","-p","ActiveState","-p","SubState"])
            print("UNIT_AFTER",p.stdout.strip(),flush=True)
            if "ActiveState=active" in p.stdout or "ActiveState=activating" in p.stdout or "ActiveState=deactivating" in p.stdout:
                stop=call(["/usr/bin/systemctl","stop",unit],timeout=12)
                print("STOP_OWN_UNIT_EXIT",stop.returncode,flush=True)
                p=call(["/usr/bin/systemctl","show",unit,"-p","LoadState","-p","ActiveState","-p","SubState"])
                print("UNIT_AFTER_STOP",p.stdout.strip(),flush=True)
            cleanup=("LoadState=not-found" in p.stdout or "ActiveState=inactive" in p.stdout or "ActiveState=failed" in p.stdout)
            need(cleanup,"UNIT_CLEANUP_UNPROVEN")
            need(shutil.rmtree.avoids_symlink_attacks,"CLEANUP_IMPLEMENTATION_UNSAFE")
            if base is not None:shutil.rmtree(base)
            need(base is None or not os.path.lexists(base),"FIXTURE_REMAINS")
            print("PASS_OWN_TRANSIENT_CLEANUP",flush=True)
        except Exception as e:
            print("BLOCK_M02_CLEANUP",type(e).__name__,str(e),flush=True);rc=51
    try:
        if before is not None:
            after=quant_snapshot("AFTER")
            need(before==after,"QUANT_SNAPSHOT_CHANGED")
            print("PASS_QUANT_SNAPSHOT_EQUAL",flush=True)
    except Exception as e:
        print("BLOCK_QUANT_SNAPSHOT",type(e).__name__,str(e),flush=True);rc=52
print("M02_APP_QUAL_EXIT",rc,flush=True)
sys.exit(rc)

JARVIS_M02_PY
```
