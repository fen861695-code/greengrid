# -*- coding: utf-8 -*-
import sys
sys.path.insert(0, r"D:\GreenGrid\backend\src")
from fastapi.testclient import TestClient
from greenflex.api import create_app
with TestClient(create_app()) as c:
    spec = c.get("/openapi.json").json()
    ok=0; bad=[]; skipped=0
    for path, ops in spec["paths"].items():
        if "get" not in ops: continue
        if "{" in path: skipped+=1; continue
        r=c.get(path); code=r.status_code
        if code==200: ok+=1
        else: bad.append((path,code)); print("!!",code,path)
    print(f"GET 200={ok}  非200={len(bad)}  跳过(带参数)={skipped}")
    for p,code in bad: print("BAD",code,p)
