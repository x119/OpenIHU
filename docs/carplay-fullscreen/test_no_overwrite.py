"""python3 -m unittest discover -s docs/carplay-fullscreen  (made-up data only)"""
import binascii, contextlib, io, os, struct, sys, tempfile, unittest, zlib
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import ihulib as L
import patch_app
import patch_os
import vbf_tool


def literals(data):
    """LZSS stream of literals only, with the end marker"""
    bits = ''.join('1' + format(b, '08b') for b in data) + '0' * 11
    bits += '0' * (-len(bits) % 8)
    return int(bits, 2).to_bytes(len(bits) // 8, 'big')


def vbf(part, *blocks):
    body = b''.join(struct.pack('>II', i, len(literals(b))) + literals(b) + struct.pack('>H', L.crc16(b))
                    for i, b in enumerate(blocks))
    return (b'vbf_version = 2.5;\r\nheader { sw_part_number = "%s"; data_format_identifier = 0x10; '
            b'file_checksum = 0x%08X; }' % (part.encode(), zlib.crc32(body)) + body)


class NoOverwrite(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.stock = self.write('Stock.vbf', vbf('12345678', b'hello world', b'second block'))
        self.other = self.write('Other.vbf', b'another stock file')
        self.blocks = os.path.join(self.dir, 'blocks')
        self.run_tool(vbf_tool, 'unpack', self.stock, self.blocks)

    def write(self, name, data):
        path = os.path.join(self.dir, name)
        with open(path, 'wb') as f:
            f.write(data)
        return path

    def read(self, path):
        with open(path, 'rb') as f:
            return f.read()

    def run_tool(self, tool, *args):
        with mock.patch.object(sys, 'argv', [tool.__name__, *args]), contextlib.redirect_stdout(io.StringIO()):
            tool.main()

    def existing_outputs(self):
        link, hard = os.path.join(self.dir, 'link.vbf'), os.path.join(self.dir, 'hard.vbf')
        os.symlink(self.stock, link); os.link(self.stock, hard)
        paths = [self.stock, self.other, link, hard]
        upper = os.path.join(self.dir, 'STOCK.VBF')
        return paths + ([upper] if os.path.exists(upper) else [])

    def refuses(self, tool, *args):
        before = self.read(self.stock), self.read(self.other)
        for out in self.existing_outputs():
            with self.subTest(tool=tool.__name__, out=os.path.basename(out)):
                with self.assertRaises(SystemExit) as stop:
                    self.run_tool(tool, *args, out)
                self.assertIn('already exists', str(stop.exception))
                self.assertEqual((self.read(self.stock), self.read(self.other)), before)

    def test_vbf_tool_pack(self):
        self.refuses(vbf_tool, 'pack', self.stock, self.blocks)

    def test_patch_app(self):
        self.refuses(patch_app, self.stock)

    def test_patch_os(self):
        self.refuses(patch_os, self.stock)

    def test_pack_unchanged_is_identical(self):
        out = os.path.join(self.dir, 'new.vbf')
        self.run_tool(vbf_tool, 'pack', self.stock, self.blocks, out)
        self.assertEqual(self.read(out), self.read(self.stock))

    def test_pack_edited_block(self):
        self.write(os.path.join('blocks', 'block0.bin'), b'HELLO world')
        out = os.path.join(self.dir, 'new.vbf')
        self.run_tool(vbf_tool, 'pack', self.stock, self.blocks, out)
        hdr, blocks = L.vbf_parse(self.read(out))
        self.assertEqual(bytes(L.lzss_decode(blocks[0][1])[0]), b'HELLO world')


if __name__ == '__main__':
    unittest.main()
