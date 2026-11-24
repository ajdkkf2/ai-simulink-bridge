"""Self-test for the aibridge environment: engine start + this MATLAB version."""
import sys, time

t0 = time.time()
try:
    import matlab.engine
    print("  [OK] import matlab.engine (%.2fs)" % (time.time() - t0))
except Exception as exc:
    print("  [FAIL] import matlab.engine: %r" % (exc,))
    sys.exit(1)

try:
    t0 = time.time()
    eng = matlab.engine.start_matlab()
    ver = eng.eval("version", nargout=1)
    print("  [OK] MATLAB engine started in %.1fs, version %s" % (time.time() - t0, ver))
    print("  [OK] jsonencode round trip:", eng.eval("jsonencode(struct('a',1))", nargout=1))
    eng.quit()
except Exception as exc:
    print("  [FAIL] start_matlab: %r" % (exc,))
    sys.exit(1)
