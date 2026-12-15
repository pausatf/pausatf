"""Check the archived forms without contacting a database or following redirects."""

from pathlib import Path
import subprocess
import unittest


CONTENT = Path(__file__).resolve().parents[1] / "content"


def run_php(program, *args, cwd=CONTENT):
    result = subprocess.run(
        ["php", "-d", "allow_url_fopen=0", "-d", "display_errors=stderr",
         "-r", program, *args],
        cwd=cwd, capture_output=True, check=True, timeout=10,
    )
    if result.stderr:
        raise AssertionError(result.stderr.decode(errors="replace"))
    return result.stdout.decode("latin1")


class LegacyFormsTests(unittest.TestCase):
    def test_club_lookup_routes_before_database_access(self):
        # Isolate the request and dispatch functions from the retired database bootstrap.
        stubs = """
            function show_club_info($number) { return json_encode($number); }
            function show_list_of_all_clubs() { return 'list'; }
            $_REQUEST = json_decode($argv[1], true);
        """
        for path in ("data/clubs.php", "indexclubsaa.php"):
            source = (CONTENT / path).read_bytes().decode("latin1")
            start = source.index("function get_request(")
            end = source.index("// start everything", start)
            program = stubs + source[start:end] + "main();"
            for request, expected in (
                ("{}", "list"), ('{"club_no":""}', "list"), ('{"club_no":"0"}', "list"),
                ('{"club_no":"007"}', "7"), ('{"club_no":"123"}', "123"),
                ('{"club_no":"12B"}', "Invalid club number."),
                ('{"club_no":[]}', "Invalid club number."),
                ('{"club_no":"99999999999999999999999"}', "Invalid club number."),
            ):
                with self.subTest(path=path, request=request):
                    self.assertEqual(run_php(program, request, cwd=(CONTENT / path).parent), expected)

    def test_club_lookup_uses_a_number_and_handles_a_missing_row(self):
        for path, driver in (("data/clubs.php", "mysqli"), ("indexclubsaa.php", "mysql")):
            source = (CONTENT / path).read_bytes().decode("latin1")
            lookup = source[source.index("function get_club_info("):source.index("function make_link(")]
            stubs = """
                namespace ArchivedDirectory;
                require 'data/club-lookup.php';
                $GLOBALS['___mysqli_ston'] = null;
                function mysql_query($query) { return array('mysql', $query); }
                function mysqli_query($connection, $query) { return array('mysqli', $query); }
                function club_row($result, $driver) {
                    list($source, $query) = $result;
                    if ($source !== $driver || $source !== $GLOBALS['argv'][2]) {
                        throw new LogicException('Unexpected directory driver');
                    }
                    return $query === 'select * FROM tblCLUBS where club_no = 7'
                        ? array('club_name' => 'Test Club') : false;
                }
                function mysql_fetch_array($result) { return club_row($result, 'mysql'); }
                function mysqli_fetch_array($result) { return club_row($result, 'mysqli'); }
            """
            program = stubs + lookup + "echo get_club_info($argv[1])['club_name'];"
            with self.subTest(driver=driver):
                self.assertEqual(run_php(program, "007", driver), "Test Club")
                self.assertIn("Could not find a club", run_php(program, "8", driver))
                self.assertEqual(run_php(program, "1B", driver), "Invalid club number.")

    def test_club_form_has_label_and_posts_to_itself(self):
        form = run_php('require "clubprofiles.php";')
        self.assertIn('<form method="post">', form)
        self.assertIn('<label for="club-number">', form)
        self.assertIn('id="club-number"', form)
        self.assertIn('name="cnum" size="10" maxlength="10" value=""', form)

    def test_redirects_stop_before_database_bootstrap(self):
        for name in ("clubs.php", "ScoreSheet-broken.php", "score-tools.php"):
            with self.subTest(name=name):
                self.assertEqual(run_php('require $argv[1]; echo "continued";', "data/" + name), "")

    def test_score_sheet_link_round_trips_query_components(self):
        link = run_php("""
            register_shutdown_function(function () {
                $_SERVER['SCRIPT_NAME'] = '/data/Score Sheet.php';
                $_REQUEST = array('rn' => 'A & B', 'club' => '7+2');
                echo add_scoresheet_link();
            });
            require 'data/ScoreSheet-broken.php';
        """)
        self.assertIn('href="Score%20Sheet.php?rn=A%20%26%20B&amp;club=7%2B2"', link)

    def test_score_sheet_fields_and_links(self):
        # PHP registers the functions before the historical redirect exits.
        result = run_php("""
            register_shutdown_function(function () {
                $_SERVER['SCRIPT_NAME'] = '/data/ScoreSheet.php';
                $_REQUEST = array('rn' => '4', 'club' => '15', 'team' => 'A & B');
                echo pass_form_variables('team');
                echo add_scoresheet_link();
                $options = array(array('A', 'A & B'), array('B', 'Team "B"'));
                echo mk_html_select('team', 'A', $options);
            });
            require 'data/ScoreSheet-broken.php';
        """)
        self.assertIn('name="team" value="A &amp; B"', result)
        self.assertIn('href="ScoreSheet.php?rn=4&amp;club=15"', result)
        self.assertIn('<option selected value="A">A &amp; B</option>', result)
        self.assertIn('Team &quot;B&quot;', result)
