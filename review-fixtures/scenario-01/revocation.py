from pathlib import Path
import os
root=Path.cwd()
src=(root/'docs/development/acceptance/stage-07/7b/fixtures/scheme-comparability.py').read_text()
src=src[:src.index('    def compare(')]
src=src.replace('"SELECTED_OBJECTS","subjectIds":["C"]','"AUTHORIZED_TYPES","subjectIds":[]').replace('"entityType":"PROCESS"','"entityType":"DEVICE"').replace('"filterValue":"RUNNING"','"filterValue":"STANDBY"')
src=src.replace('"tick":3','"tick":1')
src=src.replace('"FINAL"','"SNAPSHOT"').replace("Recovered business processes","待机设备数")
src+="""
    route=f"/runs/{parent}/business-evaluation?sequence={imported_cut}&version=3"
    def read():
        data=product.call('GET',route)
        print(data["status"],data["values"],flush=True)
        return [data["values"][0]["eligible"],int(data["values"][0]["value"])]
    print('before',read(),flush=True)
    assert read()==[3,1]
    preview=spawn(["node","node_modules/vite/bin/vite.js","preview","--port","30188","--strictPort","--host","127.0.0.1"],"vite.log",root/"frontend")
    operator_cookie=next(x.value for h in product.client.handlers if hasattr(h,'cookiejar') for x in h.cookiejar if x.name=='JSESSIONID')
    time.sleep(1)
    subprocess.run(["node","review-fixtures/scenario-01/late.cjs"],env={**os.environ,"SESSION":operator_cookie,"RUN":parent,"SEQ":str(imported_cut),"ROLE":device.MASTER,"OBJECT":device.D,"URL":frontend,"SERVICE":service},check=True)
    assert read()==[2,0]
    print("after",read())
    sibling=product.call("GET",f"/runs/{after}/business-evaluation")["values"][0]
    print("sibling",sibling["eligible"],sibling["value"])
    assert [sibling["eligible"],int(sibling["value"])]==[3,1]
finally:
    if preview: preview.terminate()
    product.close()
    protocol.close()
'''
exec(compile(bootstrap + body, str(Path(__file__)), "exec"))
"""
exec(src.replace('18463", "30388','18463", "8080'))
