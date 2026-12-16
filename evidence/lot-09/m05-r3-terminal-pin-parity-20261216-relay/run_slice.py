import importlib.util
import pathlib
import sys
import textwrap
import unittest

base = pathlib.Path(__file__).resolve().parent
subject = base / 'test/test_m05_r3_source_pin_consistency.py'
spec = importlib.util.spec_from_file_location('exact_test', subject)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
assert module.git_blob(subject.read_text(encoding='utf-8')) == '7be1a262a7942df41295e2b4cb16e172d79f29e9'
mode = sys.argv[1]
assert mode in {'red', 'green', 'duplicate'}
name = 'old.slice' if mode == 'red' else 'corrected.slice'
original = (base / name).read_text(encoding='utf-8')
# Only an AST source wrapper, never import or execute the production loop.
module.STAGE_WRITER = base / (mode + '.py')
module.STAGE_WRITER.write_text('def never_run():\n' + original * (2 if mode == 'duplicate' else 1), encoding='utf-8')
class SliceTest(module.M05R3SourcePinConsistencyTests):
    @classmethod
    def setUpClass(cls):
        cls.builder_pins = module.assignment((base / 'builder-pins.slice').read_text(encoding='utf-8'), 'pins')

name = 'test_root_terminal_output_pins_equal_builder_input_pins'
print('SCOPE=exact committed test method, overridden setup, source slices only', flush=True)
print('MODE=' + mode, flush=True)
result = unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([SliceTest(name)]))
sys.exit(0 if result.wasSuccessful() else 1)
