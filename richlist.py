"""Access the public VeChainStats table through its ordinary anonymous page session."""
import concurrent.futures
import json
import re
import subprocess

ROOT='https://vechainstats.com'
def session():
    page=subprocess.check_output(['curl','-fsSL','--max-time','35',ROOT+'/rich-list/']).decode()
    return re.search(r'id="jwt_token" value="([A-Za-z0-9_.-]+)"',page)[1]
def fetch(token,kind,page):
    url=f'{ROOT}/api/v2/token-richlist/{kind}/?{page}'
    config='header = "Authorization: Bearer '+token+'"\n'
    raw=subprocess.check_output(['curl','--config','-','-fsS','--max-time','45','--retry','2','-e',ROOT+'/rich-list/',url],input=config.encode())
    obj=json.loads(raw)
    if obj['token'].lower()!=kind or obj['meta']['page']!=page:raise ValueError('Unexpected page')
    if [int(r['rank']) for r in obj['values']]!=list(range((page-1)*50+1,page*50+1)):raise ValueError('Missing ranks')
    return obj
