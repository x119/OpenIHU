#!/usr/bin/env python3
"""OpenIHU SDK - writes ManifestFile.ini for an IHU Qt app package.

Input: a small app.conf (key = value), e.g.
    PackageID        = 0x000000FF      ; an unused ID from 0x50 to 0xFF
    PartNumber       = 49000001AA      ; 8 digits + 2 letters, also the VBF part number
    ApplicationName  = Hello Tile
    Category         = 3               ; 0 navigation, 1 media, 2 telephony, 3 other
    ViewProcess      = HelloTile.exe
    Version          = 100             ; the number units compare
    VersionName      = 1.0.0           ; the version shown to people
    MemoryKB         = 10240
    AudioPriority    = 1               ; 0 media, 1 other, 2 navi, 3 tel
    MaximizedTile    = 1

Output: UTF-16LE (BOM) INI with every key the IHU marks !MANDATORY!. Line ends
(plain LF), AppStatus "Debug" and the extra keys are those of the apps that are
known to start on a unit, as in samples/dim-custom-image/ihu/manifest.py.
"""
import re, sys

LANGS = ('ARABIC BULGARIAN CHINESE_SIMPLIFIED CHINESE_TRADITIONAL CHINESE_MANDARIN CZECH DANISH DUTCH '
         'ENG_AU ENG_UK ENG_US ESTONIAN FINNISH FLEMISH FRENCH_CA FRENCH_EU GERMAN GREEK HUNGARIAN ITALIAN '
         'JAPANESE KOREAN LATVIAN LITHUANIAN NORWEGIAN POLISH PORT_BR PORT_EU ROMANIAN RUSSIAN SLOVAK '
         'SLOVENE SPANISH_EU SPANISH_US SWEDISH THAI TURKISH').split()
# spelt as the unit's own packages spell them
TTS_LANGS = ('ARABIC CHINESE_SIMPLIED CHINESE_TRADITIONAL DANISH DUTCH ENG_AU ENG_UK ENG_US FINNISH FLEMMISH '
             'FRENCH_CA FRENCH_EU GERMAN ITALIAN JAPANESE KOREAN PORT_BR PORT_EU RUSSIAN SPANISH_EU SPANISH_US '
             'SWEDISH').split()

def main(conf, out):
    c = {}
    for ln in open(conf, encoding='utf-8'):
        ln = ln.split(';', 1)[0].strip()
        if '=' in ln:
            k, v = ln.split('=', 1); c[k.strip()] = v.strip()
    need = ('PackageID', 'PartNumber', 'ApplicationName', 'ViewProcess')
    for k in need:
        if k not in c: sys.exit('app.conf is missing ' + k)
    if not re.match(r'^\d{8}[A-Z]{2}$', c['PartNumber']): sys.exit('PartNumber must be 8 digits + 2 letters')
    pid = int(c['PackageID'], 0)
    L = ['[Common]',
         ';; !MANDATORY! Manifest file format version. (range:1-UINTMAX)', 'FormatVersion\t\t\t= 4', '',
         ';; !MANDATORY! Value uniquely set per package.', 'PackageID\t\t\t\t= 0x%08X' % pid, '',
         ';; !MANDATORY! Control number for the OTA update.', 'PartNumber\t\t\t\t= "%s"' % c['PartNumber'], '',
         ';; !MANDATORY! Qt version that application guarantees its behavior. (minimum requirement)',
         'QtVersionRequirement\t= 511', '',
         ';; !MANDATORY! Display category of QtApplication Use (0:NAVIGATION, 1:MEDIA, 2:TELEPHONY 3:OTHER)',
         'ApplicationCategory\t\t= %s' % c.get('Category', '3'), '',
         'EnableMaximizedTile\t= %s' % c.get('MaximizedTile', '1'), '',
         ';; !MANDATORY! Priority for application audio output (0:ENTERTAINMENT_MEDIA, 1:INFOTAINMENT_OTHER, 2:INFOTAINMENT_NAVI, 3:INFOTAINMENT_TEL)',
         'AudioOutputPriority\t\t= %s' % c.get('AudioPriority', '1'), '',
         ';; !MANDATORY! Version information of QtApplication.', 'ApplicationVersion\t\t= %s' % c.get('Version', '100'), '',
         ';; !MANDATORY! Minimum memory capacity for startup used by QtApplication. (unit:KB)',
         'UseApplicationMemory\t= %s' % c.get('MemoryKB', '10240'), '',
         ';; !MANDATORY! Icon name which is displayed at Application Launch Pane. (incl. extension)',
         'IconPath\t\t\t\t= "%s"' % c.get('IconPath', 'app_pane.png'), '',
         ';; !MANDATORY! Icon name which is displayed at OTA Update. (incl. extension)',
         'IconPathOTA\t\t\t\t= "%s"' % c.get('IconPathOTA', 'icon.png'), '',
         ';; !MANDATORY! Icon name which is displayed in minimized mode. (incl. extension)',
         'IconPathMinimized\t\t\t= "%s"' % c.get('IconPathMinimized', 'mini.png'), '']
    for i in range(1, 5):
        if 'ServiceProcess%d' % i in c:
            L += ['ServiceProcessName%d\t\t= "%s"' % (i, c['ServiceProcess%d' % i]),
                  'ServicePriorityLevel%d\t= %s' % (i, c.get('ServicePriority%d' % i, '1'))]
    L += [';; !MANDATORY! EXE name managing GUI. (incl. extension)', 'ViewProcessName\t\t\t= "%s"' % c['ViewProcess'], '',
          ';; !MANDATORY! Application name. (for Text display)', 'ApplicationName \t\t= "%s"' % c['ApplicationName'],
          'LegacyName\t\t\t\t= "%s"' % c['ApplicationName'], '']
    for lg in LANGS:
        L += ['[ApplicationName%s]' % lg, 'ApplicationName                    = "%s"' % c['ApplicationName']]
    L.append('')
    for lg in TTS_LANGS:
        L += ['[TTSName%s]' % lg, 'ApplicationNameTTS = "%s"' % c['ApplicationName']]
    L += ['', '[Framework]', 'BuildVersion = "v%s"' % c.get('VersionName', c.get('Version', '100')),
          'IhuGenerations = "ALL"', 'AppStatus = "Debug"', 'AppIcon = "%s"' % c.get('TileIcon', 'tile_icon.png'),
          'EnableAnalytics = false', 'ProjectApplicationName = "%s"' % c['ApplicationName'], '']
    open(out, 'wb').write('\n'.join(L).encode('utf-16'))   # 'utf-16' writes the FF FE BOM
    print('wrote %s (package 0x%08X, part %s)' % (out, pid, c['PartNumber']))

if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
