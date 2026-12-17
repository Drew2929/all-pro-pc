"""APF 2K8 team/stadium renamer (v2). Uses ros_names_v1 Writer (self-relative UTF-16BE pointers).
Teams: 384-byte records from 753745; +207 name, +211 city code. Stadiums: 36-byte records from 752637;
+31 name, +39 description (stadium index = team index).
Slugs (+35 'americans' etc.) are left alone because the game loads assets by them.
usage: python ros_teams_v1.py <in.ros> <out.ros>
"""
import struct, sys
from ros_names_v1 import Writer, rd_str, target

TEAM_BASE, TEAM_SIZE = 753745, 384
STAD_BASE, STAD_SIZE = 752637, 36

# index: (team name, city code, stadium, description)
NFL = {
    0: ('Eagles', 'PHI', 'Lincoln Financial Field', 'Home of the Philadelphia Eagles.'),
    1: ('Jets', 'NYJ', 'MetLife Stadium', 'Home of the New York Jets.'),
    2: ('Bears', 'CHI', 'Soldier Field', 'Home of the Chicago Bears on the Lakefront.'),
    3: ('Panthers', 'CAR', 'Bank of America Stadium', 'Home of the Carolina Panthers.'),
    4: ('Broncos', 'DEN', 'Empower Field at Mile High', 'Home of the Denver Broncos. The thin air helps the kicking game.'),
    5: ('Dolphins', 'MIA', 'Hard Rock Stadium', 'Home of the Miami Dolphins.'),
    6: ('Commanders', 'WAS', 'Northwest Stadium', 'Home of the Washington Commanders.'),
    7: ('Lions', 'DET', 'Ford Field', 'Home of the Detroit Lions.'),
    8: ('Cowboys', 'DAL', 'AT&T Stadium', 'Home of the Dallas Cowboys.'),
    9: ('Packers', 'GB', 'Lambeau Field', 'Home of the Green Bay Packers. The Frozen Tundra.'),
    10: ('Steelers', 'PIT', 'Acrisure Stadium', 'Home of the Pittsburgh Steelers.'),
    11: ('Giants', 'NYG', 'MetLife Stadium', 'Home of the New York Giants.'),
    12: ('Rams', 'LAR', 'SoFi Stadium', 'Home of the Los Angeles Rams.'),
    13: ('Patriots', 'NE', 'Gillette Stadium', 'Home of the New England Patriots.'),
    14: ('Browns', 'CLE', 'Huntington Bank Field', 'Home of the Cleveland Browns on the lakefront.'),
    15: ('Chiefs', 'KC', 'Arrowhead Stadium', 'Home of the Kansas City Chiefs. One of the loudest stadiums in the league.'),
    16: ('Raiders', 'LV', 'Allegiant Stadium', 'Home of the Las Vegas Raiders.'),
    17: ('Texans', 'HOU', 'NRG Stadium', 'Home of the Houston Texans.'),
    18: ('Seahawks', 'SEA', 'Lumen Field', 'Home of the Seattle Seahawks and the 12s.'),
    19: ('Cardinals', 'ARI', 'State Farm Stadium', 'Home of the Arizona Cardinals.'),
    20: ('49ers', 'SF', "Levi's Stadium", 'Home of the San Francisco 49ers.'),
    21: ('Buccaneers', 'TB', 'Raymond James Stadium', 'Home of the Tampa Bay Buccaneers.'),
    22: ('Falcons', 'ATL', 'Mercedes-Benz Stadium', 'Home of the Atlanta Falcons.'),
    23: ('Vikings', 'MIN', 'U.S. Bank Stadium', 'Home of the Minnesota Vikings.'),
}


def main():
    d = bytearray(open(sys.argv[1], 'rb').read())
    w = Writer(d)
    for i, (name, code, stad, desc) in NFL.items():
        tb = TEAM_BASE + i * TEAM_SIZE
        old = rd_str(d, target(d, tb + 207)), rd_str(d, target(d, tb + 211))
        w.point(tb + 207, name)
        w.point(tb + 211, code)
        # the scoreboard/other screens may use a second code pointer at +271
        if rd_str(d, target(d, tb + 271)) == old[1]:
            w.point(tb + 271, code)
        sb = STAD_BASE + i * STAD_SIZE
        w.point(sb + 31, stad)
        w.point(sb + 39, desc)
        print(i, old, '->', name, code, '|', rd_str(d, target(d, sb + 31)))
    open(sys.argv[2], 'wb').write(d)
    print('wrote', sys.argv[2], 'string bytes', w.pos - 0x230300)


if __name__ == '__main__':
    main()
