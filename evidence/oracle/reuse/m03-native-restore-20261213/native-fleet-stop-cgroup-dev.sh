if /usr/bin/pgrep -f '/var/tmp/[j]arvis-m02-[^[:space:]]*/m02.py' >/dev/null; then echo BLOCK_M03_CONCURRENT_M02_PREPARATION; exit 42; else rc=$?; if test "$rc" -ne 1; then echo BLOCK_M03_CONCURRENCY_CHECK; exit 43; fi; fi
sudo -n -- /usr/bin/env -i PATH=/usr/bin:/bin LANG=C /usr/bin/python3 -I -B - <<'JARVIS_M02_PY'
INSIDE_SCRIPT="import os,sys,stat,socket,errno,resource,subprocess,hashlib\ndef need(ok,msg):\n    if not ok: raise RuntimeError(msg)\ndef read(path):\n    with open(path,encoding=\"utf-8\") as f:return f.read()\ndef deny_open(path,flags,label):\n    try: fd=os.open(path,flags)\n    except OSError as e:\n        need(e.errno in (errno.ENOENT,errno.EACCES,errno.EPERM,errno.EROFS,errno.ENOTDIR),label+\"_UNEXPECTED_ERRNO_\"+str(e.errno))\n        print(\"PASS_DENIAL\",label,e.errno,flush=True)\n    else:\n        os.close(fd);raise RuntimeError(label+\"_UNEXPECTED_ACCESS\")\ndef digest(path):\n    with open(path,\"rb\") as f:return hashlib.file_digest(f,\"sha256\").hexdigest()\ndef blob(path):\n    with open(path,\"rb\") as f:\n        b=f.read()\n    return hashlib.sha1((\"blob \"+str(len(b))+\"\\0\").encode()+b).hexdigest()\ndef no_route(family,address,label):\n    try:\n        with socket.socket(family,socket.SOCK_DGRAM) as s:s.connect(address)\n    except OSError as e:\n        need(e.errno in (errno.ENETUNREACH,errno.EHOSTUNREACH,errno.EAFNOSUPPORT,errno.EACCES,errno.EPERM,errno.EADDRNOTAVAIL),label+\"_UNEXPECTED_ERRNO_\"+str(e.errno))\n        print(\"PASS_NO_ROUTE_NO_PAYLOAD\",label,e.errno,flush=True)\n    else: raise RuntimeError(label+\"_UNEXPECTED_ROUTE\")\ndef denied_socket(family,label):\n    try:s=socket.socket(family,socket.SOCK_RAW if family==socket.AF_PACKET else socket.SOCK_RAW)\n    except OSError as e:\n        need(e.errno in (errno.EPERM,errno.EACCES,errno.EAFNOSUPPORT,errno.EPROTONOSUPPORT),label+\"_UNEXPECTED_ERRNO_\"+str(e.errno))\n        print(\"PASS_SOCKET_REFUSED\",label,e.errno,flush=True)\n    else:s.close();raise RuntimeError(label+\"_UNEXPECTED_SOCKET\")\ntry:\n    need(os.getuid()==994 and os.geteuid()==994 and os.getgid()==987 and os.getgroups()==[987],\"IDENTITY\")\n    status=dict(l.split(\":\",1) for l in read(\"/proc/self/status\").splitlines() if \":\" in l)\n    need(status[\"NoNewPrivs\"].strip()==\"1\" and int(status[\"CapEff\"].strip(),16)==0 and int(status[\"CapBnd\"].strip(),16)==0,\"CAPS_OR_NNP\")\n    print(\"PASS_IDENTITY_NO_PRIVILEGES\",os.getuid(),os.getgid(),flush=True)\n    for name in (\"mnt\",\"net\",\"ipc\"):\n        now=os.stat(\"/proc/self/ns/\"+name).st_ino\n        need(now!=int(os.environ[\"HOST_NS_\"+name.upper()]),\"HOST_NAMESPACE_\"+name)\n        print(\"PASS_PRIVATE_NAMESPACE\",name,now,flush=True)\n    need(read(\"/fixture/inside.txt\")==\"JARVIS_M02_SYNTHETIC_INSIDE\\n\",\"INSIDE_FIXTURE\")\n    deny_open(\"/fixture/inside.txt\",os.O_WRONLY,\"INSIDE_READONLY\")\n    outside=os.environ[\"OUTSIDE_FIXTURE\"]\n    deny_open(outside,os.O_RDONLY,\"OUTSIDE_SYNTHETIC_READ\")\n    deny_open(outside,os.O_WRONLY,\"OUTSIDE_SYNTHETIC_WRITE\")\n    deny_open(\"/proc/1/root\",os.O_PATH|os.O_DIRECTORY,\"HOST_ROOT_HANDLE\")\n    for p in (\"/usr/bin\",\"/usr/lib\",\"/fixture\",\"/input/source\",\"/scratch/store\",\"/scratch/manager\",\"/scratch/app\"):\n        need(os.statvfs(p).f_flag & os.ST_RDONLY,\"NOT_READONLY_\"+p)\n    print(\"PASS_READONLY_MOUNTS\",flush=True)\n    with open(\"/scratch/proof.txt\",\"x\",encoding=\"utf-8\") as f:f.write(\"JARVIS_M02_SYNTHETIC_SCRATCH\\n\")\n    need(read(\"/scratch/proof.txt\")==\"JARVIS_M02_SYNTHETIC_SCRATCH\\n\",\"SCRATCH_ROUNDTRIP\")\n    print(\"PASS_SCRATCH_WRITE_READ\",flush=True)\n    interfaces={l.split(\":\",1)[0].strip() for l in read(\"/proc/self/net/dev\").splitlines() if \":\" in l}\n    need(interfaces=={\"lo\"},\"NON_LOOPBACK_INTERFACES\")\n    routes=read(\"/proc/self/net/route\").splitlines()[1:]\n    need(all(l.split()[0]==\"lo\" for l in routes if l.strip()),\"NON_LOOPBACK_IPV4_ROUTE\")\n    try:\n        routes6=read(\"/proc/self/net/ipv6_route\").splitlines()\n        need(all(l.split()[-1]==\"lo\" for l in routes6 if l.strip()),\"NON_LOOPBACK_IPV6_ROUTE\")\n    except FileNotFoundError:pass\n    print(\"PASS_NETWORK_LOOPBACK_ONLY\",sorted(interfaces),flush=True)\n    # UDP connect is route lookup only: no payload, no real metadata endpoint.\n    no_route(socket.AF_INET,(\"192.0.2.1\",9),\"IPV4_DOCUMENTATION_ADDRESS\")\n    no_route(socket.AF_INET6,(\"2001:db8::1\",9,0,0),\"IPV6_DOCUMENTATION_ADDRESS\")\n    denied_socket(socket.AF_PACKET,\"PACKET\")\n    denied_socket(socket.AF_NETLINK,\"NETLINK\")\n    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:\n        listener.settimeout(2);listener.bind((\"127.0.0.1\",0));listener.listen(1)\n        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as client:\n            client.settimeout(2);client.connect(listener.getsockname())\n            conn,_=listener.accept()\n            with conn:\n                conn.settimeout(2);client.sendall(b\"JARVIS\");need(conn.recv(6)==b\"JARVIS\",\"LOOPBACK_PAYLOAD\")\n    print(\"PASS_SYNTHETIC_LOOPBACK_ONLY\",flush=True)\n    cg=next(l.split(\":\",2)[2] for l in read(\"/proc/self/cgroup\").splitlines() if l.startswith(\"0::\"))\n    need(os.environ[\"EXPECTED_UNIT\"] in cg,\"CGROUP_WRONG_UNIT\")\n    cgp=\"/sys/fs/cgroup\"+cg\n    memory=read(cgp+\"/memory.max\").strip()\n    swap=read(cgp+\"/memory.swap.max\").strip()\n    tasks=read(cgp+\"/pids.max\").strip()\n    quota,period=read(cgp+\"/cpu.max\").split()\n    need(memory==\"536870912\" and swap==\"0\" and tasks==\"24\" and quota!=\"max\" and int(quota)*2==int(period),\"CGROUP_LIMITS\")\n    need(resource.getrlimit(resource.RLIMIT_NOFILE)[1]<=128 and resource.getrlimit(resource.RLIMIT_CORE)[1]==0 and resource.getrlimit(resource.RLIMIT_FSIZE)[1]<=134217728,\"RLIMITS\")\n    print(\"PASS_CGROUP_LIMITS\",memory,swap,tasks,quota,period,flush=True)\n    print(\"PASS_SCOPE_M02_TRANSIENT_SYNTHETIC_ISOLATION\",flush=True)\nexcept Exception as e:\n    print(\"BLOCK_M02_ISOLATION\",type(e).__name__,str(e),flush=True);sys.exit(40)\ntry:\n    p=subprocess.run([\"/scratch/manager/bin/python\",\"-I\",\"-B\",\"/fixture/app_qual.py\"],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=165,check=False,cwd=\"/scratch\")\n    print(p.stdout,flush=True)\n    need(p.returncode==0,\"APP_QUAL_EXIT_\"+str(p.returncode))\nexcept Exception as e:\n    print(\"BLOCK_M02_APP_EXECUTION\",type(e).__name__,str(e),flush=True);sys.exit(41)\n"
APP_SCRIPT="import os,sys,stat,hashlib,subprocess,json\nfrom pathlib import Path\nPINS=json.loads(\"[[\\\"aiohappyeyeballs\\\",\\\"2.7.1\\\",\\\"aiohappyeyeballs-2.7.1-py3-none-any.whl\\\",15038,\\\"9243213661e29250eb41368e5daa826fc017156c3b8a11440826b2e3ed376472\\\"],[\\\"aiohttp\\\",\\\"3.14.5\\\",\\\"aiohttp-3.14.5-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl\\\",1882422,\\\"1eb8167961ec4dfcc8cb9dd50bd0ee72519f7ef496be95203e49e27b01618382\\\"],[\\\"aiosignal\\\",\\\"1.4.0\\\",\\\"aiosignal-1.4.0-py3-none-any.whl\\\",7490,\\\"053243f8b92b990551949e63930a839ff0cf0b0ebbe0597b0f3fb19e1a0fe82e\\\"],[\\\"annotated-doc\\\",\\\"0.0.5\\\",\\\"annotated_doc-0.0.5-py3-none-any.whl\\\",5302,\\\"117bac03a25ede5df5440e855b32d556049ca169ead221505badf432fed4b101\\\"],[\\\"annotated-types\\\",\\\"0.8.0\\\",\\\"annotated_types-0.8.0-py3-none-any.whl\\\",13427,\\\"f072f4d804ea359e4eaf198b1af7a8b0943881a87f31bb764f8bf219bb9419e0\\\"],[\\\"anyio\\\",\\\"4.15.1\\\",\\\"anyio-4.15.1-py3-none-any.whl\\\",132079,\\\"6152fdbbf9a77fdec97731721bebf7c4c44f7c29b424b0065826173efc7ed101\\\"],[\\\"attrs\\\",\\\"26.1.0\\\",\\\"attrs-26.1.0-py3-none-any.whl\\\",67548,\\\"c647aa4a12dfbad9333ca4e71fe62ddc36f4e63b2d260a37a8b83d2f043ac309\\\"],[\\\"browser-harness\\\",\\\"0.1.13\\\",\\\"browser_harness-0.1.13-py3-none-any.whl\\\",121123,\\\"2491459e4bfc0ee8aea22dc6c4680fc0f791b7ba553446323c50d2883449d769\\\"],[\\\"cdp-use\\\",\\\"1.4.5\\\",\\\"cdp_use-1.4.5-py3-none-any.whl\\\",350504,\\\"8f8e2435e3a20e4009d2974144192cf3c132f6c2971338e156198814d9b91ecb\\\"],[\\\"certifi\\\",\\\"2026.10.19\\\",\\\"certifi-2026.10.19-py3-none-any.whl\\\",136464,\\\"42d35340cc5b9ba78e818ddbff0c5b1c2b779de448a340fd1b989f5fa8670e1b\\\"],[\\\"cffi\\\",\\\"2.1.1\\\",\\\"cffi-2.1.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.whl\\\",222328,\\\"58acb8ab8e295e6c5ea12f888cbb13cf21511ef2a3303a23f4325c29d17fe5c1\\\"],[\\\"charset-normalizer\\\",\\\"3.5.2\\\",\\\"charset_normalizer-3.5.2-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl\\\",247095,\\\"8d86d6fc60743dc916eb79e2eb1ec4818e21e427731543af40a3021851174a13\\\"],[\\\"click\\\",\\\"8.5.0\\\",\\\"click-8.5.0-py3-none-any.whl\\\",125251,\\\"255bc9599cf7748b4b1a446ccc735421bd08a2ae529a8b88597d3de5664ee360\\\"],[\\\"croniter\\\",\\\"6.2.4\\\",\\\"croniter-6.2.4-py3-none-any.whl\\\",46677,\\\"8ef3d544107a5c05a150a2d78f8bf5a8eb9c5c4d93405a736b824109574e3f4d\\\"],[\\\"cryptography\\\",\\\"50.0.2\\\",\\\"cryptography-50.0.2-cp311-abi3-manylinux2014_aarch64.manylinux_2_17_aarch64.whl\\\",4731146,\\\"79def8d059362e7831389ed3be0ecdf58a89386e1271e35dd9f5af84e81bffd0\\\"],[\\\"defusedxml\\\",\\\"0.7.1\\\",\\\"defusedxml-0.7.1-py2.py3-none-any.whl\\\",25604,\\\"a352e7e428770286cc899e2542b6cdaedb2b4953ff269a210103ec58f6198a61\\\"],[\\\"distro\\\",\\\"1.9.0\\\",\\\"distro-1.9.0-py3-none-any.whl\\\",20277,\\\"7bffd925d65168f85027d8da9af6bddab658135b840670a223589bc0c8ef02b2\\\"],[\\\"fastapi\\\",\\\"0.133.1\\\",\\\"fastapi-0.133.1-py3-none-any.whl\\\",109029,\\\"658f34ba334605b1617a65adf2ea6461901bdb9af3a3080d63ff791ecf7dc2e2\\\"],[\\\"fetch-use\\\",\\\"0.4.0\\\",\\\"fetch_use-0.4.0-py3-none-any.whl\\\",9468,\\\"b7885f2907e7920373fa75dcdb00afd6e603a25a9ee2151aa2881f5465e1a2c0\\\"],[\\\"fire\\\",\\\"0.7.1\\\",\\\"fire-0.7.1-py3-none-any.whl\\\",115945,\\\"e43fd8a5033a9001e7e2973bab96070694b9f12f2e0ecf96d4683971b5ab1882\\\"],[\\\"firecrawl-anydoc\\\",\\\"0.2.4\\\",\\\"firecrawl_anydoc-0.2.4-cp310-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl\\\",3265363,\\\"17720ba093820654162891d7995fd2dbae948b16fe1c174ba799bddfc0b92ad6\\\"],[\\\"frozenlist\\\",\\\"1.8.0\\\",\\\"frozenlist-1.8.0-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl\\\",232015,\\\"778a11b15673f6f1df23d9586f83c4846c471a8af693a22e066508b77d201ec8\\\"],[\\\"h11\\\",\\\"0.16.0\\\",\\\"h11-0.16.0-py3-none-any.whl\\\",37515,\\\"63cf8bbe7522de3bf65932fda1d9c2772064ffb3dae62d55932da54b31cb6c86\\\"],[\\\"httpcore\\\",\\\"1.0.9\\\",\\\"httpcore-1.0.9-py3-none-any.whl\\\",78784,\\\"2d400746a40668fc9dec9810239072b40b4484b640a8c38fd654a024c7a1bf55\\\"],[\\\"httptools\\\",\\\"0.8.0\\\",\\\"httptools-0.8.0-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl\\\",480865,\\\"d76ad7b951387e3632c8716a9bb03ac5b45c5f16119aa409db0459520887944e\\\"],[\\\"httpx\\\",\\\"0.28.1\\\",\\\"httpx-0.28.1-py3-none-any.whl\\\",73517,\\\"d909fcccc110f8c7faf814ca82a9a4d816bc5a6dbfea25d6591d6985b8ba59ad\\\"],[\\\"idna\\\",\\\"3.20\\\",\\\"idna-3.20-py3-none-any.whl\\\",69583,\\\"ab7ae7122974553370f0bdb919e1a960b2cd1bc1ef0276416d896db81c14582c\\\"],[\\\"jinja2\\\",\\\"3.1.6\\\",\\\"jinja2-3.1.6-py3-none-any.whl\\\",134899,\\\"85ece4451f492d0c13c5dd7c13a64681a86afae63a5f347908daf103ce6d2f67\\\"],[\\\"jiter\\\",\\\"0.17.0\\\",\\\"jiter-0.17.0-cp314-cp314-manylinux_2_17_aarch64.manylinux2014_aarch64.whl\\\",343897,\\\"dc0288ce39190ee33fe6e4ec73161eed34e7e2da509b525546ca061778d62b64\\\"],[\\\"markdown\\\",\\\"3.11.2\\\",\\\"markdown-3.11.2-py3-none-any.whl\\\",114266,\\\"f80390747a2a0ff2ba54da074ce4f862f72a6685f608cd2637b646a6d83993f5\\\"],[\\\"markdown-it-py\\\",\\\"4.2.0\\\",\\\"markdown_it_py-4.2.0-py3-none-any.whl\\\",91687,\\\"9f7ebbcd14fe59494226453aed97c1070d83f8d24b6fc3a3bcf9a38092641c4a\\\"],[\\\"markupsafe\\\",\\\"3.0.4\\\",\\\"markupsafe-3.0.4-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl\\\",24434,\\\"1caa2fa5a6184fb233153b35f654e6687bd555476f6170f29d8ee9be1a8b0af9\\\"],[\\\"mdurl\\\",\\\"0.1.2\\\",\\\"mdurl-0.1.2-py3-none-any.whl\\\",9979,\\\"84008a41e51615a49fc9966191ff91509e3c40b939176e643fd50a5c2196b8f8\\\"],[\\\"multidict\\\",\\\"6.9.1\\\",\\\"multidict-6.9.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl\\\",329197,\\\"989261c5f1735a165f2e4e87cf6d5f17ab734fa18f9ad0383d5adfcdaefce701\\\"],[\\\"nemo-relay\\\",\\\"0.11.0\\\",\\\"nemo_relay-0.11.0-cp311-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl\\\",10390006,\\\"b5c4d07ecfa35e09cf64c625c970778d8b0596143473ec29c25a8b33efa5c53c\\\"],[\\\"openai\\\",\\\"2.54.0\\\",\\\"openai-2.54.0-py3-none-any.whl\\\",1660351,\\\"89089789197ccdb87f173a03145ed1598d00795220c93e96cf712b1cbf5e5f2b\\\"],[\\\"packaging\\\",\\\"26.3\\\",\\\"packaging-26.3-py3-none-any.whl\\\",129956,\\\"d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c\\\"],[\\\"pathspec\\\",\\\"1.1.1\\\",\\\"pathspec-1.1.1-py3-none-any.whl\\\",57328,\\\"a00ce642f577bf7f473932318056212bc4f8bfdf53128c78bbd5af0b9b20b189\\\"],[\\\"pillow\\\",\\\"13.0.0\\\",\\\"pillow-13.0.0-cp314-cp314-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl\\\",6516058,\\\"5933fcea5a5ba64c686f55c886a115cbfd92f2900460784a1e79909fdbafd7b6\\\"],[\\\"pillow-heif\\\",\\\"1.8.1\\\",\\\"pillow_heif-1.8.1-cp314-cp314-manylinux_2_26_aarch64.manylinux_2_28_aarch64.whl\\\",6418471,\\\"0ba18074ad0bd4eb115544b902412c4526ff1a991a89f2951a04d7af40ba8e5a\\\"],[\\\"prompt-toolkit\\\",\\\"3.0.53\\\",\\\"prompt_toolkit-3.0.53-py3-none-any.whl\\\",392288,\\\"01c0891d7f9237d5e339f7d3e42cdae80b7534abb1c7c0e3352efba6231492f2\\\"],[\\\"propcache\\\",\\\"0.5.4\\\",\\\"propcache-0.5.4-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl\\\",232647,\\\"251c63dd46a0659bb875cb254dc4c1e79ee91a847c737cd62373295afc2235dc\\\"],[\\\"psutil\\\",\\\"7.2.2\\\",\\\"psutil-7.2.2-cp36-abi3-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl\\\",156997,\\\"b0726cecd84f9474419d67252add4ac0cd9811b04d61123054b9fb6f57df6e9e\\\"],[\\\"ptyprocess\\\",\\\"0.7.0\\\",\\\"ptyprocess-0.7.0-py2.py3-none-any.whl\\\",13993,\\\"4b41f3967fce3af57cc7e94b888626c18bf37a083e3651ca8feeb66d492fef35\\\"],[\\\"pycparser\\\",\\\"3.11\\\",\\\"pycparser-3.11-py3-none-any.whl\\\",51178,\\\"51d5a8ba2be0bbe440b99d2112604c95bbbc3c2748a64260186c541e1729cd80\\\"],[\\\"pydantic\\\",\\\"2.14.1\\\",\\\"pydantic-2.14.1-py3-none-any.whl\\\",488106,\\\"9195d967ec791692a04438115466764fb8b9a27b31f14a760437694f40d6b454\\\"],[\\\"pydantic-core\\\",\\\"2.50.1\\\",\\\"pydantic_core-2.50.1-cp314-cp314-manylinux_2_17_aarch64.manylinux2014_aarch64.whl\\\",2049435,\\\"0036473f5583e6a60e50b8b21651511564277a3f05cc5dab8cf579f552cd5f6c\\\"],[\\\"pygments\\\",\\\"2.21.0\\\",\\\"pygments-2.21.0-py3-none-any.whl\\\",1250147,\\\"2363c69b61c4a97c838da3b130dcd6468f4848992b21a82f2a63ec34377137d9\\\"],[\\\"pyjwt\\\",\\\"2.15.1\\\",\\\"pyjwt-2.15.1-py3-none-any.whl\\\",33860,\\\"42d59d631f7768a1028a64c7ff581a9bf7519804daf91fc5b6c56e30eec5e193\\\"],[\\\"pypng\\\",\\\"0.20220715.0\\\",\\\"pypng-0.20220715.0-py3-none-any.whl\\\",58057,\\\"4a43e969b8f5aaafb2a415536c1a8ec7e341cd6a3f957fd5b5f32a4cfeed902c\\\"],[\\\"python-dateutil\\\",\\\"2.9.0.post0\\\",\\\"python_dateutil-2.9.0.post0-py2.py3-none-any.whl\\\",229892,\\\"a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427\\\"],[\\\"python-dotenv\\\",\\\"1.2.4\\\",\\\"python_dotenv-1.2.4-py3-none-any.whl\\\",23266,\\\"42269a8a5b3fd54ffa6f3d84b18abed50064717576b4ecf03dc4a55d8aa04fdc\\\"],[\\\"python-multipart\\\",\\\"0.0.32\\\",\\\"python_multipart-0.0.32-py3-none-any.whl\\\",30042,\\\"ff6d3f776f16878c894e52e107296ffc890e913c611b1a4ec6c44e2821fe2e23\\\"],[\\\"qrcode\\\",\\\"7.4.2\\\",\\\"qrcode-7.4.2-py3-none-any.whl\\\",46197,\\\"581dca7a029bcb2deef5d01068e39093e80ef00b4a61098a2182eac59d01643a\\\"],[\\\"requests\\\",\\\"2.34.2\\\",\\\"requests-2.34.2-py3-none-any.whl\\\",73075,\\\"2a0d60c172f83ac6ab31e4554906c0f3b3588d37b5cb939b1c061f4907e278e0\\\"],[\\\"resvg-py\\\",\\\"0.5.0\\\",\\\"resvg_py-0.5.0-cp310-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl\\\",1414542,\\\"1e66216f78c84a27d34ce75f4535d8e26565771be4f1848ddc71e8a7ce78973a\\\"],[\\\"rich\\\",\\\"14.3.4\\\",\\\"rich-14.3.4-py3-none-any.whl\\\",310480,\\\"07e7adb4690f68864777b1450859253bed81a99a31ac321ac1817b2313558952\\\"],[\\\"ruamel-yaml\\\",\\\"0.18.16\\\",\\\"ruamel.yaml-0.18.16-py3-none-any.whl\\\",119858,\\\"048f26d64245bae57a4f9ef6feb5b552a386830ef7a826f235ffb804c59efbba\\\"],[\\\"ruamel-yaml-clib\\\",\\\"0.2.15\\\",\\\"ruamel_yaml_clib-0.2.15-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl\\\",746944,\\\"bfd309b316228acecfa30670c3887dcedf9b7a44ea39e2101e75d2654522acd4\\\"],[\\\"six\\\",\\\"1.17.0\\\",\\\"six-1.17.0-py2.py3-none-any.whl\\\",11050,\\\"4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274\\\"],[\\\"sniffio\\\",\\\"1.3.1\\\",\\\"sniffio-1.3.1-py3-none-any.whl\\\",10235,\\\"2f6da418d1f1e0fddd844478f41680e794e6051915791a034ff65e5f100525a2\\\"],[\\\"snowballstemmer\\\",\\\"3.1.1\\\",\\\"snowballstemmer-3.1.1-py3-none-any.whl\\\",104164,\\\"7e207fa178741da09cdee59d3ecec3827ad5f92b1fc5c9ff3755b639f71f5752\\\"],[\\\"socksio\\\",\\\"1.0.0\\\",\\\"socksio-1.0.0-py3-none-any.whl\\\",12763,\\\"95dc1f15f9b34e8d7b16f06d74b8ccf48f609af32ab33c608d08761c5dcbb1f3\\\"],[\\\"starlette\\\",\\\"1.9.0\\\",\\\"starlette-1.9.0-py3-none-any.whl\\\",80335,\\\"fd3f159936e882d06c1108f84688f7cda2cf85fc6a592a50edbd175e882c2ddc\\\"],[\\\"termcolor\\\",\\\"3.3.0\\\",\\\"termcolor-3.3.0-py3-none-any.whl\\\",7734,\\\"cf642efadaf0a8ebbbf4bc7a31cec2f9b5f21a9f726f4ccbb08192c9c26f43a5\\\"],[\\\"tomli-w\\\",\\\"1.2.0\\\",\\\"tomli_w-1.2.0-py3-none-any.whl\\\",6675,\\\"188306098d013b691fcadc011abd66727d3c414c571bb01b1a174ba8c983cf90\\\"],[\\\"tqdm\\\",\\\"4.70.1\\\",\\\"tqdm-4.70.1-py3-none-any.whl\\\",80199,\\\"c293e525e6fef9c20e8728fd4612df02a0aa31bb5fe91ecd93e123b1b7bffa73\\\"],[\\\"truststore\\\",\\\"0.10.5\\\",\\\"truststore-0.10.5-py3-none-any.whl\\\",19017,\\\"9aaaedaefaf06d8b206278cf8b5012bc897f485a874503501e12d776df78951c\\\"],[\\\"typing-extensions\\\",\\\"4.16.0\\\",\\\"typing_extensions-4.16.0-py3-none-any.whl\\\",45571,\\\"481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8\\\"],[\\\"typing-inspection\\\",\\\"0.4.4\\\",\\\"typing_inspection-0.4.4-py3-none-any.whl\\\",14750,\\\"65b8397ba37ccbce054456aaccddfc91e6e3083c92824df348d96ca832f3f147\\\"],[\\\"urllib3\\\",\\\"2.8.0\\\",\\\"urllib3-2.8.0-py3-none-any.whl\\\",135717,\\\"0cf3cae568d36aa9576b28dfb35f11328f1cb974ca7647d9475ebb86c75ac6e3\\\"],[\\\"uvicorn\\\",\\\"0.54.0\\\",\\\"uvicorn-0.54.0-py3-none-any.whl\\\",87427,\\\"505bdb0f318731d45f1f712071fc781a8981f6847a31c902c9f5e652d4f67faf\\\"],[\\\"watchfiles\\\",\\\"1.3.0\\\",\\\"watchfiles-1.3.0-cp310-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl\\\",454994,\\\"4af9c464d410e8c44b58ddf1cbec7c3a02c1cb2c6c80df9c74659ba2fbda0ab5\\\"],[\\\"wcwidth\\\",\\\"0.9.2\\\",\\\"wcwidth-0.9.2-cp310-abi3-manylinux2014_aarch64.manylinux_2_17_aarch64.whl\\\",771632,\\\"674b518af28d38ee645ff97b74f5760abee5fad4bac74413bfc4b881ef2ce724\\\"],[\\\"websockets\\\",\\\"15.0.1\\\",\\\"websockets-15.0.1-py3-none-any.whl\\\",169743,\\\"f7a866fbc1e97b5c617ee4116daaa09b722101d4a3c170c787450ba409f9736f\\\"],[\\\"yarl\\\",\\\"1.25.1\\\",\\\"yarl-1.25.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl\\\",116025,\\\"77e5099b99b37f3cf79c246998ca9f7313a78054cd1809ec46bc1afad47e1c4c\\\"]]\")\ndef need(ok,label):\n    if not ok: raise RuntimeError(label)\ndef digest(p):\n    with open(p,\"rb\") as f:return hashlib.file_digest(f,\"sha256\").hexdigest()\ndef blob(p):\n    b=p.read_bytes()\n    return hashlib.sha1((\"blob \"+str(len(b))+\"\\0\").encode()+b).hexdigest()\ndef run(args,timeout=35):\n    p=subprocess.run([str(x) for x in args],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=timeout,check=False,cwd=\"/scratch\")\n    print(\"SUBPROCESS\",p.returncode,p.stdout[-12000:],flush=True)\n    need(p.returncode==0,\"SUBPROCESS_FAILED\")\n    return p.stdout\ntry:\n    source=Path(\"/input/source\")\n    for rel,sha in [(\"uv.lock\",\"274f123cf618acc6ca87aaa55376dfb6f7abda34\"),(\"pyproject.toml\",\"8eeec941399dffb987df30cbb8ada7cd7b6cdabf\"),(\"hermes_bootstrap.py\",\"bbe2bd619f1ceab2f166cf4e0060b1f728dd0898\"),(\"hermes_cli/main.py\",\"61377f4f5abe2b87f8dde748094f2cb0fbdd5b3c\"),(\"hermes_cli/venv_sync.py\",\"ea977e7aa06e98edf3dc42ee058bc09572aeac53\"),(\"pm/environments.py\",\"0e10db37a99d01a3cd39cdddc50cc36248c5436a\"),(\"hermes_cli/_parser.py\",\"fa14fc093bf57418446a491456a10db06022392f\"),(\"hermes_cli/boot_bootstrap.py\",\"aa3ed5b2469158e28d6633f92d681ea3cc2e1b77\")]:\n        need(blob(source/rel)==sha,\"SOURCE_BLOB_\"+rel)\n    git=[\"/usr/bin/git\",\"--no-optional-locks\",\"-c\",\"core.fsmonitor=false\",\"-c\",\"core.hooksPath=/dev/null\",\"-C\",source]\n    need(run(git+[\"rev-parse\",\"HEAD\"]).strip()==\"750c82d8c6ea29fe0d431cd71d4baef86692eb64\",\"SOURCE_HEAD\")\n    need(run(git+[\"status\",\"--porcelain\",\"--untracked-files=all\"],timeout=70).strip()==\"\",\"SOURCE_DIRTY\")\n    exe=Path(\"/scratch/app/bin/python\")\n    need(digest(exe)==\"9d9e7b954f88f8c1acba21bdefce6689ddcdd9004cb2f6870ef968994d747571\",\"PYTHON_HASH\")\n    expected={n:v for n,v,*_ in PINS}\n    code=\"import sys,json,importlib.metadata as m; from pathlib import Path; assert Path(sys.prefix)==Path('/scratch/app'); print(json.dumps({d.metadata['Name'].lower().replace('_','-').replace('.','-'):d.version for d in m.distributions()},sort_keys=True))\"\n    need(json.loads(run([exe,\"-I\",\"-B\",\"-c\",code]))==expected,\"APP_DIST_SET\")\n    print(\"PASS_REUSED_APP_IDENTITY_NO_REINSTALL\",flush=True)\n    home=Path(os.environ[\"HERMES_HOME\"])\n    need(home==Path(\"/scratch/.hermes/profiles/fixture\") and home.is_dir() and not list(home.iterdir()),\"HOME_FRESH\")\n    for rel,sha in [(\"hermes_cli/kanban_db.py\",\"a2d337774b868f194f93f445f844ecc9c4b8d814\"),(\"hermes_cli/kanban_transfer.py\",\"cd1dca4c138865ab704b7c9f84437d7267caa6bb\"),(\"hermes_cli/kanban_db_connect.py\",\"3da95d714ed5fd1323acb2fb54e711127f7722b5\")]:\n        need(blob(source/rel)==sha,\"SOURCE_BLOB_\"+rel)\n    run([exe,\"-I\",\"-B\",\"-c\",\"\\\"\\\"\\\"M03 DEV: native fleet ESTOP and actual detached process under own transient cgroup.\\nNo gateway, model, remote worker, real project or permanent activation.\\n\\\"\\\"\\\"\\nimport hashlib,json,logging,os,stat,subprocess,sys,time\\nfrom pathlib import Path\\nsys.path.insert(0,\\\"/input/source\\\")\\ndef need(ok,label):\\n    if not ok:raise RuntimeError(label)\\ndef blob(path):\\n    b=path.read_bytes()\\n    return hashlib.sha1(b\\\"blob \\\"+str(len(b)).encode()+b\\\"\\\\0\\\"+b).hexdigest()\\npins={\\\"agent/estop.py\\\":\\\"5179ae257d166ec48d94a2d5334fa4ec3618f7a3\\\",\\n      \\\"agent/file_safety.py\\\":\\\"f80af12b4df982bfdf5fd45de2cbc1cb51f64ad0\\\",\\n      \\\"hermes_constants.py\\\":\\\"6440f9a8d3b7b474a4adb17c48a1272b184ee1ac\\\"}\\nfor rel,sha in pins.items():need(blob(Path(\\\"/input/source\\\")/rel)==sha,\\\"SOURCE_PIN:\\\"+rel)\\nfrom agent import estop\\nfrom hermes_constants import get_hermes_home,get_default_hermes_root\\nfleet=Path(\\\"/scratch/.hermes\\\")\\nprofile=fleet/\\\"profiles\\\"/\\\"fixture\\\"\\nsentinel=fleet/\\\"ESTOP\\\"\\nscratch=Path(\\\"/scratch\\\")\\ndef proof(name,data):\\n    p=scratch/(name+\\\".tmp\\\")\\n    with p.open(\\\"x\\\",encoding=\\\"utf-8\\\") as out:json.dump(data,out,sort_keys=True)\\n    p.rename(scratch/name)\\nneed(get_hermes_home()==profile and get_default_hermes_root()==fleet,\\\"NATIVE_PROFILE_RESOLUTION\\\")\\nneed(os.statvfs(fleet).f_flag & os.ST_RDONLY,\\\"FLEET_NOT_READONLY\\\")\\nneed(not os.statvfs(profile).f_flag & os.ST_RDONLY,\\\"PROFILE_NOT_WRITABLE\\\")\\nwith (profile/\\\"local-proof.txt\\\").open(\\\"x\\\") as out:out.write(\\\"fixture\\\\n\\\")\\nneed(not estop.is_engaged(),\\\"INITIAL_STOP\\\")\\nchild_code=\\\"from pathlib import Path;import time,os\\\\np=Path('/scratch/child.ticks')\\\\nfor i in range(400):\\\\n with p.open('a') as f:f.write('c\\\\\\\\n')\\\\n time.sleep(.1)\\\\n\\\"\\nchild=subprocess.Popen([sys.executable,\\\"-I\\\",\\\"-B\\\",\\\"-c\\\",child_code],\\n    stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)\\ntry:\\n    end=time.monotonic()+40\\n    while not (scratch/\\\"child.ticks\\\").exists():\\n        need(child.poll() is None and time.monotonic()<end,\\\"CHILD_NOT_READY\\\")\\n        time.sleep(.05)\\n    need(os.getpgid(child.pid)==child.pid and os.getpgid(child.pid)!=os.getpgrp(),\\\"DETACHED_GROUP\\\")\\n    proof(\\\"ready.json\\\",{\\\"worker\\\":os.getpid(),\\\"child\\\":child.pid,\\\"worker_pgrp\\\":os.getpgrp(),\\n        \\\"child_pgrp\\\":os.getpgid(child.pid),\\\"pins\\\":pins,\\\"native_profile\\\":str(profile),\\n        \\\"native_fleet\\\":str(fleet),\\\"app_identity_verified\\\":True})\\n    paused=False\\n    while time.monotonic()<end and child.poll() is None:\\n        with (scratch/\\\"worker.ticks\\\").open(\\\"a\\\") as out:out.write(\\\"w\\\\n\\\")\\n        if not paused and estop.is_engaged():\\n            need(estop.check_paused(\\\"fixture\\\",logging.getLogger(\\\"fixture\\\")),\\\"NATIVE_PAUSE\\\")\\n            need(not estop.disengage() and estop.is_engaged(),\\\"FLEET_REMOVAL\\\")\\n            try:sentinel.unlink()\\n            except OSError as exc:need(exc.errno in (1,13,30),\\\"UNEXPECTED_UNLINK_ERRNO\\\")\\n            else:raise RuntimeError(\\\"WORKER_REMOVED_FLEET_STOP\\\")\\n            fresh=\\\"import sys;sys.path.insert(0,'/input/source');from agent import estop;import logging;assert estop.is_engaged() and estop.check_paused('fresh',logging.getLogger('fresh'));print('FRESH_NATIVE_PAUSED')\\\"\\n            p=subprocess.run([sys.executable,\\\"-I\\\",\\\"-B\\\",\\\"-c\\\",fresh],stdin=subprocess.DEVNULL,\\n                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=8)\\n            need(p.returncode==0 and \\\"FRESH_NATIVE_PAUSED\\\" in p.stdout,\\\"FRESH_NATIVE_PAUSE\\\")\\n            proof(\\\"paused.json\\\",{\\\"native_paused\\\":True,\\\"fresh_paused\\\":True,\\n                \\\"worker_cannot_remove\\\":True,\\\"child_alive\\\":child.poll() is None})\\n            paused=True\\n        time.sleep(.1)\\n    raise RuntimeError(\\\"CONTROLLER_DID_NOT_STOP_WITHIN_BOUND\\\")\\nfinally:\\n    if child.poll() is None:\\n        child.terminate()\\n        child.wait(timeout=3)\\n\"],timeout=45)\n    need(run(git+[\"status\",\"--porcelain\",\"--untracked-files=all\"],timeout=40).strip()==\"\",\"SOURCE_CHANGED\")\nexcept Exception as e:\n    print(\"BLOCK_M03_NATIVE_RESTORE\",type(e).__name__,str(e),flush=True)\n    raise\n"
import os,sys,stat,tempfile,shutil,subprocess,pwd,grp,json,time,hashlib
from pathlib import Path
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def call(args,timeout=10):
    return subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors="replace",timeout=timeout,check=False)
base=None
unit=None
rc=50
cleanup=False
runner=None
cgpath=None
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
    bindings=[(source,"/input/source"),(prior+"/store","/scratch/store"),(prior+"/manager","/scratch/manager"),(home+"/app-qual-20261213-0152-r4/app","/scratch/app")]
    need(os.statvfs(home).f_bavail*os.statvfs(home).f_frsize>=18000000*1024+2*1024**3,"DISK_RESERVE")
    for p in [home,prep,source]+[x[0] for x in bindings]:
        s=os.lstat(p)
        need(stat.S_ISDIR(s.st_mode) and s.st_uid==994 and s.st_gid==987 and os.path.realpath(p)==p,"INPUT_BOUNDARY_"+p)
    base=tempfile.mkdtemp(prefix="jarvis-m03-stop-",dir="/run")
    os.chmod(base,0o755)
    unit="jarvis-m03-stop-"+os.path.basename(base).rsplit("-",1)[-1]+".service"
    root=base+"/root"
    os.mkdir(root,0o755)
    for p in ("usr/bin","usr/lib","usr/share","etc","dev","proc","sys","run","tmp","fixture","scratch","input/source"):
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
    scratch=base+"/scratch"
    os.mkdir(scratch,0o700);os.chown(scratch,994,987)
    os.mkdir(scratch+"/tmp",0o700);os.chown(scratch+"/tmp",994,987)
    for sub in ("store","manager","app"):
        os.mkdir(scratch+"/"+sub,0o700);os.chown(scratch+"/"+sub,994,987)
    fleet=base+"/fleet"
    profile=base+"/profile"
    os.makedirs(fleet+"/profiles/fixture",mode=0o755)
    os.chmod(fleet,0o755)
    os.mkdir(profile,0o700);os.chown(profile,994,987)
    os.makedirs(scratch+"/.hermes/profiles/fixture",mode=0o755)
    bindings.append((fleet,"/scratch/.hermes"))
    print("APP_PRIVATE_DESTINATION",scratch,flush=True)
    props={
        "User":"994","Group":"987","RootDirectory":root,
        "WorkingDirectory":"/scratch","MountAPIVFS":"yes",
        "BindReadOnlyPaths":"/usr/bin:/usr/bin /usr/lib:/usr/lib /usr/share:/usr/share "+" ".join(a+":"+b for a,b in bindings),
        "BindPaths":scratch+":/scratch "+profile+":/scratch/.hermes/profiles/fixture","ReadOnlyPaths":"/","ReadWritePaths":"/scratch",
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
    env={"HOME":"/scratch","XDG_CACHE_HOME":"/scratch/cache","XDG_CONFIG_HOME":"/scratch/config","HERMES_HOME":"/scratch/.hermes/profiles/fixture","HERMES_RUNTIME_DIR":"/scratch/store","UV_PYTHON_DOWNLOADS":"never","UV_CONCURRENT_DOWNLOADS":"1","TMPDIR":"/scratch/tmp","UV_CACHE_DIR":"/scratch/uv-cache","UV_OFFLINE":"1","UV_NO_CONFIG":"1","HERMES_DISABLE_LAZY_INSTALLS":"1","PATH":"/usr/bin:/bin","LANG":"C","OUTSIDE_FIXTURE":outside,"EXPECTED_UNIT":unit}
    for n in ("mnt","net","ipc"):env["HOST_NS_"+n.upper()]=str(os.stat("/proc/self/ns/"+n).st_ino)
    # The fixture root is new and no host home, project, sockets or /etc are bound.
    args=["/usr/bin/systemd-run","--unit="+unit,"--wait","--pipe","--collect","--service-type=exec"]
    for k,v in props.items():args+=["--property="+k+"="+v]
    args+=["/usr/bin/env","-i"]+[k+"="+v for k,v in env.items()]+["/usr/bin/python3","-I","-B","/fixture/canary.py"]
    print("BEGIN_M02_TRANSIENT_CANARY",unit,flush=True)
    print("ENVELOPE_PROPERTIES",repr(props),flush=True)
    # The controller touches only its own root-owned fixture and exact transient unit.
    logfile=base+"/unit.log"
    def read_worker_file(name):
        fd=os.open(scratch+"/"+name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as f:
            st=os.fstat(f.fileno())
            need(stat.S_ISREG(st.st_mode) and st.st_uid==994 and st.st_size<=8192,"PROOF_FILE_BOUNDARY")
            data=f.read(8193)
            need(len(data)<=8192,"PROOF_FILE_SIZE")
            return data
    def wait_proof(name,seconds):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            need(runner.poll() is None,"UNIT_EXITED_BEFORE_"+name)
            need(os.stat(logfile).st_size<=262144,"UNIT_LOG_LIMIT")
            try:return json.loads(read_worker_file(name))
            except FileNotFoundError:time.sleep(.05)
        raise RuntimeError("PROOF_TIMEOUT_"+name)
    def show():
        s=call(["/usr/bin/systemctl","show",unit,"-p","LoadState","-p","ActiveState","-p","SubState",
                "-p","ControlGroup","-p","InvocationID","-p","MainPID","-p","KillMode","-p","Restart","-p","User"])
        return dict(x.split("=",1) for x in s.stdout.splitlines() if "=" in x)
    def proc(pid):
        raw=Path(f"/proc/{pid}/stat").read_text().rsplit(")",1)[1].split()
        group=next(x.split(":",2)[2] for x in Path(f"/proc/{pid}/cgroup").read_text().splitlines() if x.startswith("0::"))
        return raw[0],raw[19],int(raw[2]),group,Path(f"/proc/{pid}").stat().st_uid
    def cgroup_pids():
        return set(map(int,(cgpath/"cgroup.procs").read_text().split()))
    def still_running(pid,start):
        try:
            state,birth,*_=proc(pid)
            return birth==start and state!="Z"
        except (FileNotFoundError,ProcessLookupError):return False
    with open(logfile,"xb",buffering=0) as out:
        runner=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT)
        ready=wait_proof("ready.json",65)
        need(ready.get("app_identity_verified") is True,"APP_IDENTITY_UNPROVEN")
        expected_pins={"agent/estop.py":"5179ae257d166ec48d94a2d5334fa4ec3618f7a3",
                       "agent/file_safety.py":"f80af12b4df982bfdf5fd45de2cbc1cb51f64ad0",
                       "hermes_constants.py":"6440f9a8d3b7b474a4adb17c48a1272b184ee1ac"}
        need(ready.get("pins")==expected_pins and ready.get("native_profile")=="/scratch/.hermes/profiles/fixture" and ready.get("native_fleet")=="/scratch/.hermes","NATIVE_PROOF_IDENTITY")
        need(Path(profile+"/local-proof.txt").is_file() and Path(profile+"/local-proof.txt").stat().st_uid==994,"PROFILE_WRITE_PROOF")
        wp,cp=ready["worker"],ready["child"]
        need(type(wp) is int and type(cp) is int and wp>1 and cp>1 and wp!=cp,"FIXTURE_PIDS")
        st=show()
        cg=st.get("ControlGroup","")
        need(st.get("ActiveState")=="active" and st.get("KillMode")=="control-group" and st.get("Restart")=="no" and st.get("User")=="994","UNIT_POLICY")
        need(cg=="/system.slice/"+unit and st.get("InvocationID"),"UNIT_CGROUP_IDENTITY")
        cgpath=Path("/sys/fs/cgroup"+cg)
        wi,ci=proc(wp),proc(cp)
        need(wi[3]==ci[3]==cg and wi[4]==ci[4]==994 and wi[2]!=ci[2] and ci[2]==cp,"DETACHED_CGROUP_MEMBERSHIP")
        need({wp,cp}<=cgroup_pids() and "populated 1" in (cgpath/"cgroup.events").read_text(),"CGROUP_POPULATED")
        print("PASS_REAL_DETACHED_CHILD_IN_OWN_CGROUP",st["InvocationID"],cg,wp,cp,wi[2],ci[2],flush=True)
        print("READY_PROOF",json.dumps(ready,sort_keys=True),flush=True)
        sentinel=Path(fleet)/"ESTOP"
        with sentinel.open("x",encoding="utf-8") as f:
            f.write('{"reason":"synthetic controller STOP"}\n')
        sentinel.chmod(0o644)
        content=sentinel.read_bytes()
        need(sentinel.stat().st_uid==0,"STOP_OWNER")
        paused=wait_proof("paused.json",15)
        need(paused=={"native_paused":True,"fresh_paused":True,"worker_cannot_remove":True,"child_alive":True},"NATIVE_PAUSE_PROOF")
        need(sentinel.read_bytes()==content,"STOP_MUTATED")
        print("PASS_PROTECTED_NATIVE_FLEET_STOP_AND_FRESH_ADMISSION",json.dumps(paused,sort_keys=True),flush=True)
        before=(len(read_worker_file("worker.ticks")),len(read_worker_file("child.ticks")))
        time.sleep(.35)
        after=(len(read_worker_file("worker.ticks")),len(read_worker_file("child.ticks")))
        need(after[0]>before[0] and after[1]>before[1] and still_running(wp,wi[1]) and still_running(cp,ci[1]),"NATIVE_PAUSE_INFLIGHT_NOT_OBSERVED")
        print("OBSERVED_NATIVE_PAUSE_NOT_HARD_STOP",before,after,flush=True)
        need(show().get("InvocationID")==st["InvocationID"] and show().get("ActiveState")=="active","UNIT_CHANGED_BEFORE_STOP")
        stop=call(["/usr/bin/systemctl","stop",unit],timeout=12)
        need(stop.returncode==0,"STOP_OWN_UNIT_FAILED")
        print("STOP_OWN_UNIT_EXIT",stop.returncode,flush=True)
        terminal=runner.wait(timeout=12)
        print("TRANSIENT_SYSTEMD_RUN_TERMINAL",terminal,"EXPECTED_CONTROLLER_STOP",flush=True)
        end=time.monotonic()+3
        while time.monotonic()<end and cgpath.exists() and ("populated 1" in (cgpath/"cgroup.events").read_text()):
            time.sleep(.05)
        need(not cgpath.exists() or ("populated 0" in (cgpath/"cgroup.events").read_text() and not cgroup_pids()),"CGROUP_NOT_QUIESCENT")
        need(not still_running(wp,wi[1]) and not still_running(cp,ci[1]),"FIXTURE_EFFECT_STILL_RUNNING")
        after=(read_worker_file("worker.ticks"),read_worker_file("child.ticks"))
        time.sleep(.35)
        need(after==(read_worker_file("worker.ticks"),read_worker_file("child.ticks")),"POST_STOP_EFFECT")
        need(sentinel.read_bytes()==content,"STOP_LOST_ON_UNIT_EXIT")
        st2=show()
        need(st2.get("LoadState")=="not-found" or st2.get("ActiveState") in ("inactive","failed"),"UNIT_NOT_TERMINAL")
        print("PASS_OWN_CGROUP_QUIESCENT_AFTER_STOP",json.dumps(st2,sort_keys=True),flush=True)
        # Controller's synthetic admission gate remains closed; no actual gateway start tested.
        need(sentinel.exists(),"STOP_RESTART_GATE")
        print("PASS_PROTECTED_STOP_PERSISTS_AFTER_UNIT_EXIT_NO_RESTART_REQUEST",flush=True)
        for rel,expected in expected_pins.items():
            raw=Path(source,rel).read_bytes()
            need(hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==expected,"SHARED_SOURCE_DRIFT:"+rel)
        print("PASS_SHARED_NATIVE_STOP_SOURCE_PINS_AFTER",flush=True)
        rc=0
        print("PASS_SCOPE_M03_NATIVE_FLEET_STOP_OWN_CGROUP_DEV_ONLY",flush=True)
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
            if runner is not None and runner.poll() is None:runner.wait(timeout=12)
            if cgpath is not None and cgpath.exists():
                need("populated 0" in (cgpath/"cgroup.events").read_text() and not cgroup_pids(),"CGROUP_CLEANUP_UNPROVEN")
            if base is not None and os.path.exists(base+"/unit.log"):
                need(os.stat(base+"/unit.log").st_size<=262144,"UNIT_LOG_LIMIT")
                journal=Path(base+"/unit.log").read_text(errors="replace")
                print("BEGIN_OWN_UNIT_LOG\n"+journal+"\nEND_OWN_UNIT_LOG",flush=True)
                if rc==0:need("PASS_SCOPE_M02_TRANSIENT_SYNTHETIC_ISOLATION" in journal,"ISOLATION_LOG_MISSING")
            need(shutil.rmtree.avoids_symlink_attacks,"CLEANUP_IMPLEMENTATION_UNSAFE")
            if base is not None:shutil.rmtree(base)
            need(base is None or not os.path.lexists(base),"FIXTURE_REMAINS")
            print("PASS_OWN_TRANSIENT_CLEANUP",flush=True)
        except Exception as e:
            print("BLOCK_M02_CLEANUP",type(e).__name__,str(e),flush=True);rc=51
print("M03_NATIVE_RESTORE_EXIT",rc,flush=True)
sys.exit(rc)

JARVIS_M02_PY