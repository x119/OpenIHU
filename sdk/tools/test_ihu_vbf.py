"""python3 -m unittest discover -s sdk/tools  (made-up data only)"""
import binascii, contextlib, importlib.util, io, os, struct, tempfile, unittest, zipfile, zlib

spec = importlib.util.spec_from_file_location('ihu_vbf', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ihu-vbf.py'))
tool = importlib.util.module_from_spec(spec); spec.loader.exec_module(tool)


def zipped(*names):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as zf:
        for n in names:
            zf.writestr(n, b'data')
    return buf.getvalue()


def vbf(name, payload):
    body = b''.join(struct.pack('>II', a, len(p)) + p + struct.pack('>H', binascii.crc_hqx(p, 0xffff))
                    for a, p in ((tool.ADDR_NAME, name), (tool.ADDR_ZIP, payload)))
    return b'vbf_version = 2.5;\r\nheader{ file_checksum = 0x%08X; }' % zlib.crc32(body) + body


class Unpack(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = os.path.realpath(tmp.name)
        self.out = os.path.join(self.root, 'work', 'out')

    def unpack(self, data):
        path = os.path.join(self.root, 'in.vbf')
        with open(path, 'wb') as f:
            f.write(data)
        with contextlib.redirect_stdout(io.StringIO()):
            tool.unpack(path, self.out)

    def files(self):
        return sorted(os.path.relpath(os.path.join(d, f), self.root) for d, _, fs in os.walk(self.root) for f in fs)

    def test_normal_package(self):
        self.unpack(vbf(b'0x00000030.zip', zipped('a.txt', 'app/b.txt')))
        self.assertEqual(self.files(), ['in.vbf', 'work/out/0x00000030.zip', 'work/out/pkg/a.txt', 'work/out/pkg/app/b.txt'])

    def test_pack_then_unpack(self):
        pkg = os.path.join(self.root, 'src'); os.makedirs(pkg)
        with open(os.path.join(pkg, 'ManifestFile.ini'), 'w') as f:
            f.write('PackageID = 0x00000030\nPartNumber = 12345678AA\n')
        made = os.path.join(self.root, 'made.vbf')
        with contextlib.redirect_stdout(io.StringIO()):
            tool.pack(pkg, made)
            tool.unpack(made, self.out)
        self.assertTrue(os.path.isfile(os.path.join(self.out, 'pkg', 'ManifestFile.ini')))

    def test_unsafe_block_names(self):
        outside = os.path.join(self.root, 'escaped')
        for name in (b'../escaped', b'../../escaped', outside.encode(), b'..\\escaped', b'C:escaped', b'..', b'.', b'', b'pkg', b'a\0b'):
            with self.subTest(name=name):
                with self.assertRaises(SystemExit):
                    self.unpack(vbf(name, zipped('a.txt')))
                self.assertEqual(self.files(), ['in.vbf'])

    def test_symlink_in_output_folder(self):
        os.makedirs(self.out)
        os.symlink(os.path.join(self.root, 'victim'), os.path.join(self.out, 'x.zip'))
        with self.assertRaises(SystemExit):
            self.unpack(vbf(b'x.zip', zipped('a.txt')))
        self.assertFalse(os.path.exists(os.path.join(self.root, 'victim')))

    def test_bad_zip_member_leaves_nothing(self):
        with self.assertRaises(SystemExit):
            self.unpack(vbf(b'x.zip', zipped('../../escaped')))
        self.assertEqual(self.files(), ['in.vbf'])


if __name__ == '__main__':
    unittest.main()
