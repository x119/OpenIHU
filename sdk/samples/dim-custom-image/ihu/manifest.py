"""app.conf, and the ManifestFile.ini made from it."""

import os

NAME_LANGS = ("ARABIC BULGARIAN CHINESE_SIMPLIFIED CHINESE_TRADITIONAL CHINESE_MANDARIN CZECH DANISH DUTCH ENG_AU ENG_UK "
              "ENG_US ESTONIAN FINNISH FLEMISH FRENCH_CA FRENCH_EU GERMAN GREEK HUNGARIAN ITALIAN JAPANESE KOREAN LATVIAN "
              "LITHUANIAN NORWEGIAN POLISH PORT_BR PORT_EU ROMANIAN RUSSIAN SLOVAK SLOVENE SPANISH_EU SPANISH_US SWEDISH "
              "THAI TURKISH").split()
# the section names a unit's own packages use, spelt as they spell them
TTS_LANGS = ("ARABIC CHINESE_SIMPLIED CHINESE_TRADITIONAL DANISH DUTCH ENG_AU ENG_UK ENG_US FINNISH FLEMMISH FRENCH_CA "
             "FRENCH_EU GERMAN ITALIAN JAPANESE KOREAN PORT_BR PORT_EU RUSSIAN SPANISH_EU SPANISH_US SWEDISH").split()


def read_conf(path):
    """the settings in app.conf, {name: text}"""
    conf = {}
    for ln in open(path, encoding="utf-8"):
        ln = ln.split(";", 1)[0]
        if "=" in ln:
            k, v = ln.split("=", 1)
            conf[k.strip()] = v.strip()
    return conf


def write_manifest(c, out):
    """ManifestFile.ini from the settings c, in the layout of a package that is known to start on a unit:
    UTF-16 with a byte-order mark, plain line feeds, this key order, AppStatus "Debug".
    (The first car test showed a tile that would not open with the earlier layout.)"""
    name, exe = c["ApplicationName"], c["ViewProcess"]
    L = ["[Common]",
         "FormatVersion           = 4",
         "PackageID               = 0x%08X" % int(c["PackageID"], 0),
         'PartNumber              = "%s"' % c["PartNumber"],
         'ApplicationName         = "%s"' % name,
         'ViewProcessName         = "%s"' % exe,
         "QtVersionRequirement    = 511",
         "ApplicationCategory     = %s" % c.get("Category", "3"),
         "AudioOutputPriority     = %s" % c.get("AudioPriority", "1"),
         "ApplicationVersion      = %s" % c["Version"],
         "UseApplicationMemory    = %s" % c.get("MemoryKB", "10240"),
         'IconPath                = "app_pane.png"',
         'IconPathOTA             = "icon.png"',
         'IconPathMinimized       = "mini.png"',
         "EnableMaximizedTile     = %s" % c.get("MaximizedTile", "1"),
         'LegacyName              = "%s"' % name]
    L += ['ServiceProcessName%d\t\t= "%s"' % (i, c["ServiceProcess%d" % i]) for i in range(1, 5) if "ServiceProcess%d" % i in c]
    L.append("")
    for lang in NAME_LANGS:
        L += ["[ApplicationName%s]" % lang, 'ApplicationName                       = "%s"' % name]
    L.append("")
    for lang in TTS_LANGS:
        L += ["[TTSName%s]" % lang, 'ApplicationNameTTS     = "%s"' % name]
    project = os.path.splitext(exe)[0]
    L += ["", "[Framework]", 'BuildVersion = "v%s"' % c["VersionName"], 'IhuGenerations = "ALL"', 'AppStatus   = "Debug"',
          'AppIcon     = "tile_icon.png"', 'ProjectApplicationName = "%s"' % project, 'ProjectName = "%s"' % project, ""]
    open(out, "wb").write("\n".join(L).encode("utf-16"))
