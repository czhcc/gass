"""Extend the original local provider with mapped positions and independent charges.
Uses the same approval, fork, revocation and late-response paths."""
from pathlib import Path
import os

root = Path.cwd()
source = (root/'review-fixtures/scenario-01/revocation.py').read_text()
source = source[:source.rindex('exec(src.replace')]
exec(source)
src = src.replace('scenario-01/late.cjs', 'scenario-02/late.cjs')
extra = """
    original_reply=protocol.mcp_reply
    def located(query):
        response=original_reply(query)
        if query['method']=='tools/call':
            response['result']['structuredContent']['entities'][0]['properties'].update(easting=114,northing=23,charge=771)
        return response
    protocol.mcp_reply=located
    call=product.call
    def mapped(method,path,*args,**kwargs):
        if method=="POST" and path=="/worlds":
            for item in args[0]['entities']:
                item["properties"].update(easting=113,northing=22,charge=5)
        if method=="POST" and path=="/scenarios" and args[0].get("expansionPolicy"):
            for provider in args[0]["expansionPolicy"]["sources"].values():
                fields=provider["mapping"]["entities"]["device"]["fields"]
                for name in ["easting","northing","charge"]:
                    fields[name]=dict(internalName=name,unit="INTEGER")
        response=call(method,path,*args,**kwargs)
        return response
    product.call=mapped
"""
src=src.replace('    scenarios = device.seed',extra+'    scenarios = device.seed')
src=src.replace('    saved = product.call', '''
    metric=dict(contract["definitions"][0],id="paid",aggregate="SUM",name="Actual cost",field="charge",unit="CNY")
    del metric["filterField"],metric["filterValue"]
    contract["definitions"].extend([metric,dict(metric,id="combined",name="Two periods",field=None,aggregate="DERIVED",expression="ADD paid paid")])
    saved = product.call''')
src=src.replace('    print(\'before\',read()', '''    assert int(product.call("GET",route)["values"][2]["value"])==1562
    print('before',read()''')
src=src.replace('    assert read()==[2,0]', '''
    assert read()==[2,0]
    assert int(product.call("GET",route)["values"][2]["value"])==20
    summary=product.call("GET",f"/runs/{parent}/business-report?sequence={imported_cut}")
    assert device.D not in json.dumps(summary)
    for a,b in [(parent,after),(after,parent)]:
        result=product.call("GET",f"/runs/business-comparison?control={a}&scheme={b}&metric=combined")
        assert result["schemes"][1]["comparability"]!="COMPARABLE"
        assert all(row["rank"] is None for row in result["schemes"])
    assert int(product.call("GET",f"/runs/{after}/business-evaluation")["values"][2]["value"])==1562''')
exec(src.replace('18463", "30388','18463", "8080'))
