# Read the project files without creating a generated script beside the launcher.
# Only the RAM workspace receives the assembled helper and shell modules.




"""Read modular sources and assemble the RAM helper in memory (no build writes)."""
import json,pathlib,re,sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
MODULES=('progress.sh','downloads.sh','resolve-sources.sh','toolchain.sh','build-common.sh','verify-build.sh')
def load_data():
    order=json.loads((ROOT/'src/library-order.json').read_text())
    if len(order)!=len(set(order)):raise ValueError('Duplicate library ID')
    catalog=[];patches={};runtime={}
    for key in order:
        if not re.fullmatch(r'[A-Za-z0-9_-]+',key):raise ValueError('Invalid library ID')
        folder=ROOT/'libraries'/key
        item=json.loads((folder/'recipe.json').read_text())
        if item['id']!=key:raise ValueError('Recipe ID mismatch: '+key)
        catalog.append(item)
        runtime['library-builds/'+key+'.sh']=(folder/'build.sh').read_text()
        if (folder/'patch.py').exists():patches[key]=(folder/'patch.py').read_text()
    for name in MODULES:runtime['modules/'+name]=(ROOT/'src'/name).read_text()
    return catalog,patches,runtime


# Embed the recipes as data so the worker no longer needs to read the project folder.




def helper_source():
    catalog,patches,runtime=load_data()
    return ('CATALOG = '+repr(catalog)+'\nPATCHES = '+repr(patches)+'\nRUNTIME_FILES = '+repr(runtime)+'\n'+(ROOT/'src/helper.py').read_text())



if __name__=='__main__':
    if sys.argv[1:]!=['helper']:raise SystemExit('Usage: payload.py helper')
    sys.stdout.write(helper_source())
