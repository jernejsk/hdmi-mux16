"""Print JLC library info for LCSC codes: python3 gen/jlcinfo.py C25744 C1525 ..."""
import json
import sys
import urllib.request

URL = 'https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList'


def info(code):
    body = json.dumps({'keyword': code, 'currentPage': 1, 'pageSize': 5}).encode()
    req = urllib.request.Request(URL, data=body, headers={'Content-Type': 'application/json', 'User-Agent': 'Mozilla/5.0'})
    d = json.load(urllib.request.urlopen(req, timeout=30))
    for c in ((d.get('data') or {}).get('componentPageInfo') or {}).get('list') or []:
        if c.get('componentCode') == code:
            return c
    return None


if __name__ == '__main__':
    for code in sys.argv[1:]:
        c = info(code)
        if not c:
            print('%-10s NOT FOUND' % code)
            continue
        lib = 'PREF' if c.get('preferredComponentFlag') else {'base': 'BASIC', 'expand': 'ext'}.get(c.get('componentLibraryType'))
        print('%-10s %-6s st=%-8s %-28s %-12s %s' % (code, lib, c.get('stockCount'), (c.get('componentModelEn') or '')[:28],
              (c.get('componentSpecificationEn') or '')[:12], (c.get('describe') or '')[:70]))
