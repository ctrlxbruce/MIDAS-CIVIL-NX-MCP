"""The Civil NX window on this PC, for the few things the API cannot do. Works only on windows of the Civil NX program:
lists windows, dialogs and controls, reads text, and presses one named control after a yes. Never types passwords or keys."""
import os, re, time
from midas_client import MidasError
EXE = os.environ.get('MIDAS_GUI_EXE') or r'(cvlw|civil).*\.exe'
def _w():
    try: import win32api, win32con, win32gui, win32process
    except ImportError: raise MidasError('Window control needs Windows and the package pywin32.')
    return win32api, win32con, win32gui, win32process
def exe(h):
    A, C, G, P = _w()
    try:
        _, pid = P.GetWindowThreadProcessId(h); k = A.OpenProcess(0x1000, False, pid)                       # PROCESS_QUERY_LIMITED_INFORMATION
        try: return P.GetModuleFileNameEx(k, 0), pid
        except Exception:
            import ctypes, ctypes.wintypes as T
            b = ctypes.create_unicode_buffer(1024); n = T.DWORD(1024); return (b.value if ctypes.windll.kernel32.QueryFullProcessImageNameW(int(k), 0, b, ctypes.byref(n)) else ''), pid
        finally: A.CloseHandle(k)
    except Exception: return '', 0
def version(path):
    A, *_ = _w()
    try: v = A.GetFileVersionInfo(path, '\\'); return '%d.%d.%d.%d' % (v['FileVersionMS'] >> 16, v['FileVersionMS'] & 65535, v['FileVersionLS'] >> 16, v['FileVersionLS'] & 65535)
    except Exception: return None
def windows():
    """Visible top windows of Civil NX: the main window and open dialogs"""
    A, C, G, P = _w(); o = []
    def add(h, _):
        if G.IsWindowVisible(h):
            p, pid = exe(h)
            if p and re.search(EXE, os.path.basename(p), re.I): o.append({'window': h, 'title': G.GetWindowText(h), 'dialog': G.GetClassName(h) == '#32770' or bool(G.GetWindow(h, C.GW_OWNER)), 'answers': bool(G.IsWindowEnabled(h)), 'exe': p, 'pid': pid})
        return True
    G.EnumWindows(add, None); return [x for x in o if x['title'] or x['dialog']]
def state():
    W = windows(); m = next((x for x in W if not x['dialog'] and x['title']), None); d = [x for x in W if x['dialog'] and x['title']]
    if not W: return {'running': False, 'note': 'No Civil NX window was found on this PC.'}
    g = re.search(r'([A-Za-z]:[\\/][^\]\[*?"<>|]+?\.mcb|[^\\/\[\]*?"<>|]+\.mcb)', m['title'], re.I) if m else None
    return {'running': True, 'main_window': m and m['title'], 'document': g[1].strip() if g else None, 'version': version(W[0]['exe']), 'open_dialogs': [{'window': x['window'], 'title': x['title']} for x in d], 'main_window_answers': bool(m and m['answers']), 'note': 'An open dialog usually stops the API until someone closes it.' if d else ''}
def controls(h):
    A, C, G, P = _w(); o = []
    def add(c, _):
        t = G.GetWindowText(c); k = G.GetClassName(c)
        if G.IsWindowVisible(c) and (t or k in ('Button', 'Edit', 'ComboBox', 'SysListView32', 'SysTreeView32')): o.append({'control': c, 'kind': k, 'text': t.replace('&', ''), 'can_be_used': bool(G.IsWindowEnabled(c)), 'id': G.GetDlgCtrlID(c)})
        return True
    try: G.EnumChildWindows(h, add, None)
    except Exception: pass
    return o
def mine(h):
    w = next((x for x in windows() if x['window'] == h), None)
    if not w: raise MidasError('This window is not open any more, or it does not belong to Civil NX. Read the windows again.')
    return w
def press(h, text, seconds=20):
    """Presses the one button with this text in a dialog of Civil NX, then waits a limited time and reports what is open."""
    A, C, G, P = _w(); w = mine(h)
    if not w['dialog']: raise MidasError('Only buttons of dialogs are pressed, not of the main window.')
    B = [c for c in controls(h) if c['kind'] == 'Button' and c['text'].strip().lower() == text.strip().lower()]
    if len(B) != 1: raise MidasError('%s button "%s" in "%s". Buttons: %s' % ('No' if not B else 'More than one', text, w['title'], ', '.join(c['text'] for c in controls(h) if c['kind'] == 'Button')))
    if not B[0]['can_be_used']: raise MidasError('The button is greyed out.')
    before = {x['window'] for x in windows()}; G.PostMessage(B[0]['control'], C.BM_CLICK, 0, 0); t = time.time()+seconds
    while time.time() < t:
        time.sleep(.3); now = windows(); ids = {x['window'] for x in now}; new = [x for x in now if x['window'] not in before and x['dialog']]
        if new: return {'pressed': text, 'result': 'A NEW DIALOG OPENED. Nothing more was pressed; read it first.', 'dialogs': [{'window': x['window'], 'title': x['title'], 'text': [c['text'] for c in controls(x['window']) if c['text']][:20]} for x in new]}
        if h not in ids: return {'pressed': text, 'result': 'The dialog closed.'}
    return {'pressed': text, 'result': 'The dialog is still open after %d s.' % seconds}
def save_picture(h, file):
    """Picture of one Civil NX window"""
    A, C, G, P = _w(); mine(h); import ctypes, win32ui
    from PIL import Image
    l, t, r, b = G.GetWindowRect(h); w, k = r-l, b-t
    if w < 5 or k < 5: raise MidasError('The window is minimised.')
    d = G.GetWindowDC(h); m = win32ui.CreateDCFromHandle(d); s = m.CreateCompatibleDC(); bm = win32ui.CreateBitmap(); bm.CreateCompatibleBitmap(m, w, k); s.SelectObject(bm)
    try: ctypes.windll.user32.PrintWindow(h, s.GetSafeHdc(), 2); Image.frombuffer('RGB', (w, k), bm.GetBitmapBits(True), 'raw', 'BGRX', 0, 1).save(file)
    finally: G.DeleteObject(bm.GetHandle()); s.DeleteDC(); m.DeleteDC(); G.ReleaseDC(h, d)
    return file
