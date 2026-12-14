import json, re, subprocess, time

RESOURCE_MESSAGE_ID = 'ae8f7b866b0347b9af31fe1c80b127c0'
INGRESS_CAP = 350000000
ACCOUNT_FIELDS = 'MESSAGE_ID,UNIT,INVOCATION_ID,IP_METRIC_INGRESS_BYTES,_BOOT_ID,_PID,_UID'


def accounting_id(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{32}', value) is not None and value != '0'*32


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError('DUPLICATE_FIELD')
        obj[key] = value
    return obj


def counter(value):
    if not isinstance(value, str) or re.fullmatch(r'[0-9]{1,20}', value) is None:
        raise ValueError('INVALID_COUNTER')
    n = int(value)
    if n >= 2**63:
        raise ValueError('INVALID_COUNTER')
    return n


def final_ingress(text, unit, invocation, boot, since_us, sampled):
    if not accounting_id(invocation) or not accounting_id(boot):
        raise ValueError('UNVERIFIED_INVOCATION_OR_BOOT')
    if type(since_us) is not int or since_us < 0 or type(sampled) is not int or sampled < 0:
        raise ValueError('INVALID_OBSERVATION')
    lines = text.splitlines()
    if len(lines) != 1:
        raise ValueError('MISSING_OR_MULTIPLE_FINAL_RECORDS')
    obj = json.loads(lines[0], object_pairs_hook=unique_object)
    if not isinstance(obj, dict):
        raise ValueError('INVALID_RECORD')
    expected = {'MESSAGE_ID':RESOURCE_MESSAGE_ID, 'UNIT':unit, 'INVOCATION_ID':invocation, '_BOOT_ID':boot, '_PID':'1', '_UID':'0'}
    if any(obj.get(k) != v for k,v in expected.items()):
        raise ValueError('UNTRUSTED_OR_WRONG_RECORD')
    if counter(obj.get('__MONOTONIC_TIMESTAMP')) < since_us:
        raise ValueError('STALE_RECORD')
    total = counter(obj.get('IP_METRIC_INGRESS_BYTES'))
    if total < sampled:
        raise ValueError('COUNTER_REGRESSION')
    if total > INGRESS_CAP:
        raise ValueError('FINAL_DOWNLOAD_CAP')
    return total


def read_final_ingress(unit, invocation, boot, since_us, sampled):
    if not accounting_id(invocation) or not accounting_id(boot):
        raise ValueError('UNVERIFIED_INVOCATION_OR_BOOT')
    args = ['/usr/bin/journalctl','--no-pager','-n','2','-o','json','--output-fields='+ACCOUNT_FIELDS,'UNIT='+unit,'MESSAGE_ID='+RESOURCE_MESSAGE_ID,'INVOCATION_ID='+invocation,'_BOOT_ID='+boot,'_PID=1','_UID=0']
    for attempt in range(3):
        result = subprocess.run(args,capture_output=True,text=True,timeout=3,check=True)
        if result.stdout.strip():
            return final_ingress(result.stdout,unit,invocation,boot,since_us,sampled)
        if attempt != 2:
            time.sleep(0.25)
    raise ValueError('MISSING_OR_MULTIPLE_FINAL_RECORDS')
