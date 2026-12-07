"""Music palettes + event-driven SFX. music(palette, dur, beat) / sfx(events, dur) -> numpy arrays at 48 kHz."""
import numpy as np
SR = 48000
_r = np.random.default_rng(5)
def _place(b, s, at, g=1.0):
    i = int(at*SR); j = min(len(b), i+len(s))
    if 0 <= i < len(b): b[i:j] += s[:j-i]*g
def _conv(x, ir):
    n = len(x)+len(ir)-1; m = 1 << (n-1).bit_length(); return np.fft.irfft(np.fft.rfft(x, m)*np.fft.rfft(ir, m), m)[:len(x)]
def reverb(x, sec=2.5, wet=0.4):
    L = int(SR*sec); tt = np.arange(L)/SR; ir = _r.normal(0, 1, L)*np.exp(-tt*6.9/sec); ir[:480] = 0
    y = _conv(x, ir); y *= np.abs(x).max()/(np.abs(y).max()+1e-9); return x*(1-wet) + y*wet
def tone(f, L, dec=3.0, harm=((1, 1), (2, .3), (3, .12), (4.2, .06))):
    n = int(SR*L); tt = np.arange(n)/SR
    return sum(a*np.sin(2*np.pi*f*h*tt) for h, a in harm)*np.exp(-tt*dec)*(1-np.exp(-tt*400))
def _bp(x, lo, hi):
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1/SR); X[(f < lo) | (f > hi)] *= 0.03; return np.fft.irfft(X, len(x))
def music(palette, dur, beat):
    N = int(SR*dur); t = np.arange(N)/SR; out = np.zeros(N)
    if palette == 'tanpura':
        Sa = 138.59
        for f, a in [(Sa/2, .55), (Sa, .5), (Sa*1.5, .3), (Sa*2, .22)]:
            out += a*np.sin(2*np.pi*f*t + _r.uniform(0, 6))*(1 + .3*np.sin(2*np.pi*.11*t))
        seq = [Sa*1.5, Sa*2, Sa*2, Sa]; k = 0; x = beat/2
        while x < dur:
            n = int(SR*4); tt = np.arange(n)/SR
            s = sum((.62**h)*np.sin(2*np.pi*seq[k % 4]*(h+1)*tt) for h in range(10))*np.exp(-tt*1.1)*(1-np.exp(-tt*80))
            _place(out, s, x, .2); x += beat; k += 1
    else:
        C = 261.63; chords = [[C/2, C*.75, C, C*1.25], [C*.5625, C*1.125, C*1.5, C*1.875], [C*.42, C*1.26, C*1.68, C*2.1], [C*.5, C, C*1.333, C*2]]
        for k in range(int(dur/5)+1):
            n = int(SR*6.5); tt = np.arange(n)/SR; s = sum(np.sin(2*np.pi*f*tt + _r.uniform(0, 6))/(1+i*.4) for i, f in enumerate(chords[k % 4]))
            _place(out, s*np.minimum(1, tt/1.2)*np.minimum(1, (6.5-tt)/1.5), k*5, .18)
        pent = [C*2, C*2.25, C*2.5, C*3, C*3.33, C*4]; pat = [0, 2, 4, 5, 3, 2, 4, 1]; x = 0.0; i = 0
        while x < dur: _place(out, tone(pent[pat[i % 8]], 1.8, 2.4, ((1, 1), (3, .25), (5.4, .08))), x, .11); x += .5; i += 1
    out = reverb(out*np.minimum(1, t/0.4)*np.minimum(1, (dur-t)/0.4 + 0.6), 2.6, .4)
    return out/np.abs(out).max()
def sfx(events, dur):
    N = int(SR*dur); out = np.zeros(N); C = 261.63
    for typ, at, ln in events:
        if typ == 'pop': _place(out, tone(1100, .25, 25, ((1, 1), (2.5, .2))), at, .5)
        elif typ == 'tick': _place(out, tone(1400, .08, 60, ((1, 1),)), at, .35)
        elif typ == 'chime':
            for f0, dl in [(C*4, 0), (C*5, .06), (C*6, .12), (C*8, .18)]: _place(out, tone(f0, 3, 1.5), at + dl, .35)
        elif typ == 'bell': _place(out, tone(C*3, 3.5, 1.2, ((1, 1), (2.76, .4), (5.4, .2))), at, .3)
        elif typ in ('riser', 'whoosh'):
            L = min(ln, 4.0) if typ == 'riser' else 0.6; n = int(SR*L); tt = np.arange(n)/SR
            f = 220*np.exp(np.log(4)*tt/L); s = np.sin(2*np.pi*np.cumsum(f)/SR)*.25*(tt/L)**2 + _bp(_r.normal(0, 1, n), 1500, 8000)*.15*(np.sin(np.pi*tt/L) if typ == 'whoosh' else (tt/L)**2)
            _place(out, s, at - (0.3 if typ == 'whoosh' else 0), .8 if typ == 'riser' else .4)
        elif typ == 'boom':
            n = int(SR*3); tt = np.arange(n)/SR; s = np.sin(2*np.pi*(70*np.exp(-tt*3)+32)*tt)*np.exp(-tt*1.6) + _bp(_r.normal(0, 1, n), 300, 6000)*np.exp(-tt*3.5)*.45
            _place(out, s/np.abs(s).max(), at, 1.0)
    out = reverb(out, 1.4, .25); return out/(np.abs(out).max() + 1e-9)
