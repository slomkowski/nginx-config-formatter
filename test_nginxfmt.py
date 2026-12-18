#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""Unit tests for nginxfmt module."""
import contextlib
import io
import logging
import pathlib
import shutil
import sys
import tempfile
import unittest

import nginxfmt

__author__ = "Michał Słomkowski"
__license__ = "Apache 2.0"


class TestFormatter(unittest.TestCase):

    def __init__(self, method_name: str = ...) -> None:
        super().__init__(method_name)
        logging.basicConfig(level=logging.DEBUG)  # todo fix logging in debug

        fmt_options = nginxfmt.FormatterOptions()
        fmt_options.line_endings = '\n'  # force Unix LF for tests
        self.fmt = nginxfmt.Formatter(fmt_options)

        fmt_options_crlf = nginxfmt.FormatterOptions()
        fmt_options_crlf.line_endings = '\r\n'  # CRLF formatter
        self.fmt_crlf = nginxfmt.Formatter(fmt_options_crlf)

    def check_formatting(self, original_text: str, formatted_text: str, formatter=None):
        self.assertMultiLineEqual(formatted_text, (formatter if formatter else self.fmt).format_string(original_text))

    def check_stays_the_same(self, text: str):
        self.assertMultiLineEqual(text, self.fmt.format_string(text))

    def _check_variable_tags_symmetry(self, text):
        self.assertMultiLineEqual(text,
                                  self.fmt._strip_variable_template_tags(self.fmt._apply_variable_template_tags(text)))

    def test_collapse_variable1(self):
        self.check_formatting("   lorem ipsum ${ dol   } amet", "lorem ipsum ${dol} amet\n")

    def test_concatenated_template_variables(self):
        self.check_stays_the_same("env A=${a}_${b};\n")
        self.check_stays_the_same("env B=${first_name}${last_name}123${suffix};\n")

    def test_join_opening_parenthesis(self):
        self.assertEqual(["foo", "bar {", "johan {", "tee", "ka", "}"],
                         self.fmt._join_opening_bracket(("foo", "bar {", "johan", "{", "tee", "ka", "}")))

    def test_clean_lines(self):
        self.assertEqual(["ala", "ma", "{", "kota", "}", "to;", "", "ook"],
                         self.fmt._clean_lines(("ala", "ma  {", "kota", "}", "to;", "", "ook")))

        self.assertEqual(["ala", "ma", "{", "{", "kota", "}", "to", "}", "ook"],
                         self.fmt._clean_lines(("ala", "ma  {{", "kota", "}", "to}", "ook")))

        self.assertEqual(["{", "ala", "ma", "{", "{", "kota", "}", "to", "}"],
                         self.fmt._clean_lines(("{", "ala  ", "ma  {{", "  kota ", "}", " to} ")))

        self.assertEqual(["{", "ala", "# ma  {{", "kota", "}", "to", "}", "# }"],
                         self.fmt._clean_lines(("{", "ala  ", "# ma  {{", "  kota ", "}", " to} ", "# }")))

        self.assertEqual(["{", "ala", "# ma  {{", r"rewrite /([\d]{2}) /up/$1.html last;", "}", "to", "}"],
                         self.fmt._clean_lines(
                             ("{", "ala  ", "# ma  {{", r"  rewrite /([\d]{2}) /up/$1.html last;  ", "}", " to", "}")))

        self.assertEqual(["{", "ala", "# ma  {{", "aa last;", "bb to;", "}"],
                         self.fmt._clean_lines(("{", "ala  ", "# ma  {{", " aa last;  bb  to; ", "}")))

        self.assertEqual(["{", "aa;", "b b \"cc;   dd; ee \";", "ssss;", "}"],
                         self.fmt._clean_lines(("{", "aa; b  b \"cc;   dd; ee \"; ssss;", "}")))

        self.assertEqual([r"location ~ /\.ht", "{"], self.fmt._clean_lines([r"location ~ /\.ht {", ]))

    def test_perform_indentation(self):
        self.assertEqual([
            "foo bar {",
            "    fizz bazz;",
            "}"], self.fmt._perform_indentation(("foo bar {", "fizz bazz;", "}")))

        self.assertEqual([
            "foo bar {",
            "    fizz bazz {",
            "        lorem ipsum;",
            "        asdf asdf;",
            "    }",
            "}"], self.fmt._perform_indentation(("foo bar {", "fizz bazz {", "lorem ipsum;", "asdf asdf;", "}", "}")))

        self.assertEqual([
            "foo bar {",
            "    fizz bazz {",
            "        lorem ipsum;",
            "        # }",
            "    }",
            "}",
            "}",
            "foo {"],
            self.fmt._perform_indentation(("foo bar {", "fizz bazz {", "lorem ipsum;", "# }", "}", "}", "}", "foo {")))

        self.assertEqual([
            "foo bar {",
            "    fizz bazz {",
            "        lorem ipsum;",
            "    }",
            "}",
            "}",
            "foo {"],
            self.fmt._perform_indentation(("foo bar {", "fizz bazz {", "lorem ipsum;", "}", "}", "}", "foo {")))

    def test_strip_line(self):
        self.assertEqual("foo", self.fmt._strip_line("  foo  "))
        self.assertEqual("bar foo", self.fmt._strip_line("   bar   foo  "))
        self.assertEqual("bar foo", self.fmt._strip_line("   bar \t  foo  "))
        self.assertEqual('lorem ipsum " foo  bar zip "', self.fmt._strip_line('  lorem   ipsum   " foo  bar zip " '))
        self.assertEqual('lorem ipsum " foo  bar zip " or "  dd aa  " mi',
                         self.fmt._strip_line('  lorem   ipsum   " foo  bar zip "  or \t "  dd aa  "  mi'))

    def test_apply_bracket_template_tags(self):
        self.assertEqual(
            "\"aaa___TEMPLATE_BRACKET_OPENING_TAG___dd___TEMPLATE_BRACKET_CLOSING_TAG___bbb\"".splitlines(),
            self.fmt._apply_bracket_template_tags("\"aaa{dd}bbb\"".splitlines()))
        self.assertEqual(
            "\"aaa___TEMPLATE_BRACKET_OPENING_TAG___dd___TEMPLATE_BRACKET_CLOSING_TAG___bbb\"cc{cc}cc\"dddd___TEMPLATE_BRACKET_OPENING_TAG___eee___TEMPLATE_BRACKET_CLOSING_TAG___fff\"".splitlines(),
            self.fmt._apply_bracket_template_tags("\"aaa{dd}bbb\"cc{cc}cc\"dddd{eee}fff\"".splitlines()))

    def test_strip_bracket_template_tags1(self):
        self.assertEqual("\"aaa{dd}bbb\"", self.fmt._strip_bracket_template_tags(
            "\"aaa___TEMPLATE_BRACKET_OPENING_TAG___dd___TEMPLATE_BRACKET_CLOSING_TAG___bbb\""))

    def test_apply_bracket_template_tags1(self):
        self.assertEqual(
            "\"aaa___TEMPLATE_BRACKET_OPENING_TAG___dd___TEMPLATE_BRACKET_CLOSING_TAG___bbb\"cc{cc}cc\"dddd___TEMPLATE_BRACKET_OPENING_TAG___eee___TEMPLATE_BRACKET_CLOSING_TAG___fff\"".splitlines(),
            self.fmt._apply_bracket_template_tags("\"aaa{dd}bbb\"cc{cc}cc\"dddd{eee}fff\"".splitlines()))

    def test_variable_template_tags(self):
        self.assertEqual("foo bar ___TEMPLATE_VARIABLE_OPENING_TAG___myvar___TEMPLATE_VARIABLE_CLOSING_TAG___",
                         self.fmt._apply_variable_template_tags("foo bar ${myvar}"))
        self._check_variable_tags_symmetry("lorem ipsum ${dolor} $amet")
        self._check_variable_tags_symmetry("lorem ipsum ${dolor} $amet\nother $var and ${var_name2}")

    def test_umlaut_in_string(self):
        self.check_formatting(
            "# Statusseite für Monitoring freigeben \n" +
            "# line above contains german umlaut causing problems \n" +
            "location /nginx_status {\n" +
            "    stub_status on;\n" +
            "  access_log off;\n" +
            "  allow 127.0.0.1;\n" +
            "    deny all;\n" +
            "}",
            "# Statusseite für Monitoring freigeben\n" +
            "# line above contains german umlaut causing problems\n" +
            "location /nginx_status {\n" +
            "    stub_status on;\n" +
            "    access_log off;\n" +
            "    allow 127.0.0.1;\n" +
            "    deny all;\n" +
            "}\n"
        )

    def test_empty_lines_removal(self):
        self.check_formatting(
            "\n  foo bar {\n" +
            "       lorem ipsum;\n" +
            "}\n\n\n",
            "foo bar {\n" +
            "    lorem ipsum;\n" +
            "}\n")

        self.check_formatting(
            "\n  foo bar {\n\n\n\n\n\n" +
            "       lorem ipsum;\n" +
            "}\n\n\n",
            "foo bar {\n\n\n" +
            "    lorem ipsum;\n" +
            "}\n")

        self.check_formatting(
            "  foo bar {\n" +
            "       lorem ipsum;\n" +
            " kee {\n" +
            "caak;  \n" +
            "}}",
            "foo bar {\n" +
            "    lorem ipsum;\n" +
            "    kee {\n" +
            "        caak;\n" +
            "    }\n" +
            "}\n")

    def test_template_variables_with_dollars1(self):
        self.check_formatting('server {\n' +
                              '   # commented ${line} should not be touched\n' +
                              'listen 80 default_server;\n' +
                              'server_name localhost;\n' +
                              'location / {\n' +
                              'proxy_set_header X-User-Auth "In ${cookie_access_token} ${ other}";\n' +
                              'proxy_set_header X-User-Other "foo ${bar}";\n' +
                              '}\n' +
                              '}',
                              'server {\n' +
                              '    # commented ${line} should not be touched\n' +
                              '    listen 80 default_server;\n' +
                              '    server_name localhost;\n' +
                              '    location / {\n' +
                              '        proxy_set_header X-User-Auth "In ${cookie_access_token} ${ other}";\n' +
                              '        proxy_set_header X-User-Other "foo ${bar}";\n' +
                              '    }\n' +
                              '}\n')

    def test_template_variables_with_dollars2(self):
        self.check_formatting(' some_tag { with_templates "my ${var} and other ${ invalid_variable_use   }  "; }\n' +
                              '# in my line\n',
                              'some_tag {\n' +
                              '    with_templates "my ${var} and other ${ invalid_variable_use   }  ";\n' +
                              '}\n' +
                              '# in my line\n')

    def test_backslash3(self):
        self.check_formatting('location ~ /\.ht {\n' +
                              'deny all;\n' +
                              '}',
                              'location ~ /\.ht {\n' +
                              '    deny all;\n' +
                              '}\n')

    def test_backslash2(self):
        """If curly braces are withing quotation marks, we treat them as part of the string, not syntax structure.
        Writing '${ var }' is not valid in nginx anyway, so we slip collapsing these altogether. May be changed in
        the future. """
        self.check_formatting(
            ' tag { wt  ~  /\.ht \t "my ${some some} and  ~  /\.ht \tother ${comething in  curly braces  }  "; }\n' +
            '# in my line\n',

            'tag {\n' +
            '    wt ~ /\.ht "my ${some some} and  ~  /\.ht \tother ${comething in  curly braces  }  ";\n' +
            '}\n' +
            '# in my line\n')

    def test_multi_semicolon(self):
        self.check_formatting('location /a { \n' +
                              'allow   127.0.0.1; allow  10.0.0.0/8; deny all; \n' +
                              '}\n',
                              'location /a {\n' +
                              '    allow 127.0.0.1;\n' +
                              '    allow 10.0.0.0/8;\n' +
                              '    deny all;\n' +
                              '}\n')

    def test_quotes1(self):
        self.check_formatting(
            '''add_header Alt-Svc 'h3-25=":443"; ma=86400'; add_header Alt-Svc 'h3-29=":443"; ma=86400';''',
            '''add_header Alt-Svc 'h3-25=":443"; ma=86400';\n''' +
            '''add_header Alt-Svc 'h3-29=":443"; ma=86400';\n''')

    def test_quotes2(self):
        self.check_formatting(
            '''add_header Alt-Svc "h3-23=':443'; ma=86400"; add_header Alt-Svc 'h3-29=":443"; ma=86400';''',
            '''add_header Alt-Svc "h3-23=':443'; ma=86400";\n''' +
            '''add_header Alt-Svc 'h3-29=":443"; ma=86400';\n''')

    def test_loading_utf8_file(self):
        tmp_file = pathlib.Path(tempfile.mkstemp('utf-8')[1])
        try:
            shutil.copy('test-files/umlaut-utf8.conf', tmp_file)
            self.fmt.format_file(tmp_file)
            # todo perform some tests on result file
        finally:
            tmp_file.unlink()

    def test_loading_latin1_file(self):
        tmp_file = pathlib.Path(tempfile.mkstemp('latin1')[1])
        try:
            shutil.copy('test-files/umlaut-latin1.conf', tmp_file)
            self.fmt.format_file(tmp_file)
            # todo perform some tests on result file
        finally:
            tmp_file.unlink()

    def test_issue_15(self):
        self.check_formatting(
            'section { server_name "~^(?<tag>[0-9a-f]{8}\-[0-9a-f]{4}\-[0-9a-f]{4}\-[0-9a-f]{4}\-[0-9a-f]{12})\.a\.b\.com$"; }',
            'section {\n    server_name "~^(?<tag>[0-9a-f]{8}\-[0-9a-f]{4}\-[0-9a-f]{4}\-[0-9a-f]{4}\-[0-9a-f]{12})\.a\.b\.com$";\n}\n')

    def test_issue_11(self):
        self.check_formatting("   #   3 spaces\n" +
                              "#  2 spaces\n" +
                              "        # 1 space",
                              "#   3 spaces\n" +
                              "#  2 spaces\n" +
                              "# 1 space\n")

        # everything after # is left as is (except trimming trailing whitespaces)
        self.check_formatting("""        #if (!-f $request_filename) {
            #  rewrite ^/static/?(.*)$ /static.php?resource=$1 last;   
        #""",
                              "#if (!-f $request_filename) {\n" +
                              "#  rewrite ^/static/?(.*)$ /static.php?resource=$1 last;\n" +
                              "#\n")

    def test_issue_20_1(self):
        self.check_stays_the_same("# comment 1\n" +
                                  "tag {\n" +
                                  "    # comment 2\n" +
                                  "    code;\n" +
                                  "    #     comment 3\n" +
                                  "    subtag {\n" +
                                  "        code;\n" +
                                  "        #  comment 4\n" +
                                  "        #\n" +
                                  "    }\n" +
                                  "    #  comment 5\n" +
                                  "}\n")

    def test_issue_20_2(self):
        self.check_formatting(
            "location /nginx_status {\n" +
            "# Don't break \n" +
            "    stub_status on;\n" +
            "  access_log off;\n" +
            "  allow 127.0.0.1;\n" +
            "      deny all;\n" +
            "}",
            "location /nginx_status {\n" +
            "    # Don't break\n" +
            "    stub_status on;\n" +
            "    access_log off;\n" +
            "    allow 127.0.0.1;\n" +
            "    deny all;\n" +
            "}\n"
        )
        self.check_formatting(
            "location /nginx_status {\n" +
            "# Don\"t break \n" +
            "    stub_status on;\n" +
            "  access_log off;\n" +
            "  allow 127.0.0.1;\n" +
            "      deny all;\n" +
            "}",
            "location /nginx_status {\n" +
            "    # Don\"t break\n" +
            "    stub_status on;\n" +
            "    access_log off;\n" +
            "    allow 127.0.0.1;\n" +
            "    deny all;\n" +
            "}\n"
        )

    def test_issue_16(self):
        self.check_formatting(
            "location /example { allow 192.168.0.0/16; deny all; }",
            "location /example {\n"
            "    allow 192.168.0.0/16;\n"
            "    deny all;\n"
            "}\n")

    def test_issue_9(self):
        self.check_formatting(
            (
                """http {\n"""
                """    log_format le_json '{"time":"$time_iso8601", '\n"""
                """    '"client_agent":"$client_agent",\n"""
                """    '"user_agent":"$http_user_agent"}';\n"""
                """}\n"""
            ),
            (
                """http {\n"""
                """    log_format le_json '{"time":"$time_iso8601", '\n"""
                """    '"client_agent":"$client_agent",\n"""
                """    '"user_agent":"$http_user_agent"}';\n"""
                """}\n"""
            ),
        )

    def test_custom_indentation(self):
        fo = nginxfmt.FormatterOptions()
        fo.indentation = 2
        fmt2 = nginxfmt.Formatter(fo)
        self.assertMultiLineEqual("{\n"
                                  "  foo bar;\n"
                                  "}\n",
                                  fmt2.format_string(
                                      "  { \n"
                                      "     foo    bar;\n"
                                      "}\n"))

    def test_max_empty_lines_default(self):
        self.check_formatting(
            "foo bar {\n\n\n\n\n" +
            "    lorem ipsum;\n" +
            "}\n",
            "foo bar {\n\n\n" +
            "    lorem ipsum;\n" +
            "}\n")  # 5 newlines collapsed to 3 (= 2 empty lines)

    def test_max_empty_lines_1(self):
        fo = nginxfmt.FormatterOptions()
        fo.line_endings = '\n'
        fo.max_empty_lines = 1
        fmt1 = nginxfmt.Formatter(fo)
        self.check_formatting(
            "foo bar {\n\n\n\n\n" +
            "    lorem ipsum;\n" +
            "}\n",
            "foo bar {\n\n" +
            "    lorem ipsum;\n" +
            "}\n",  # 5 newlines collapsed to 2 (= 1 empty line)
            fmt1)

    def test_max_empty_lines_5(self):
        fo = nginxfmt.FormatterOptions()
        fo.line_endings = '\n'
        fo.max_empty_lines = 5  # Allow up to 5 empty lines
        fmt5 = nginxfmt.Formatter(fo)
        self.check_formatting(
            "foo bar {\n\n\n\n\n\n\n" +  # Excess empty lines beyond 5
            "    lorem ipsum;\n\n\n\n\n\n\n\n\n\n" +
            "}\n",
            "foo bar {\n\n\n\n\n\n" +  # Up to 5 empty lines allowed
            "    lorem ipsum;\n\n\n\n\n\n" +
            "}\n",  # Input with 5 empty lines retains them
            fmt5)

    def test_max_empty_lines_zero(self):
        fo = nginxfmt.FormatterOptions()
        fo.line_endings = '\n'
        fo.max_empty_lines = 0
        fmt0 = nginxfmt.Formatter(fo)
        self.check_formatting(
            "foo bar {\n\n\n\n\n" +
            "    lorem ipsum;\n" +
            "}\n",
            "foo bar {\n" +
            "    lorem ipsum;\n" +
            "}\n",  # all empty lines removed
            fmt0)

    def test_crlf_1(self):
        self.check_formatting(
            "location /example \r\n{\r\nallow 192.168.0.0/16; deny all;\r\n}\n",
            "location /example {\n"
            "    allow 192.168.0.0/16;\n"
            "    deny all;\n"
            "}\n")

        self.check_formatting(
            "location /example \r\n{\r\nallow 192.168.0.0/16; deny all;\r\n}\n",
            "location /example {\r\n"
            "    allow 192.168.0.0/16;\r\n"
            "    deny all;\r\n"
            "}\r\n",
            formatter=self.fmt_crlf)


class TestStandaloneRun(unittest.TestCase):

    def __init__(self, method_name: str = ...) -> None:
        super().__init__(method_name)
        logging.basicConfig(level=logging.DEBUG)  # todo fix logging in debug

    @contextlib.contextmanager
    def input_test_file(self, file_name):
        tmp_file = pathlib.Path(tempfile.mkstemp('utf-8')[1])
        try:
            logging.debug("Input file saved to", tmp_file)
            shutil.copy('test-files/' + file_name, tmp_file)
            yield str(tmp_file)
            # todo perform some tests on result file
        finally:
            tmp_file.unlink()

    # todo better tests of standalone mode?
    def test_print_result(self):
        with self.input_test_file('not-formatted-1.conf') as input_file:
            nginxfmt._standalone_run(['-p', input_file])

    def test_print_result_line_endings_windows(self):
        f = io.StringIO()
        with self.input_test_file('not-formatted-1.conf') as input_file:
            with contextlib.redirect_stdout(f):
                nginxfmt._standalone_run(['--line-endings=windows', '-p', input_file])
        output = f.getvalue()
        self.assertEqual(output.count('\r\n'), 5)

    def test_print_result_line_endings_unix(self):
        f = io.StringIO()
        with self.input_test_file('not-formatted-1.conf') as input_file:
            with contextlib.redirect_stdout(f):
                nginxfmt._standalone_run(['--line-endings=unix', '-p', input_file])
        output = f.getvalue()
        self.assertEqual(output.count('\r\n'), 0)
        self.assertEqual(output.count('\n'), 5)

    def test_max_empty_lines_cli(self):
        f = io.StringIO()
        input_text = "foo bar {\n\n\n\n\nlorem ipsum;\n}\n"
        old_stdin = sys.stdin
        try:
            sys.stdin = io.TextIOWrapper(io.BytesIO(input_text.encode('utf-8')))
            with contextlib.redirect_stdout(f):
                nginxfmt._standalone_run(['--line-endings=unix', '--max-empty-lines=1', '-'])
        finally:
            sys.stdin = old_stdin
        output = f.getvalue()
        self.assertNotIn('\n\n\n', output)
        self.assertIn('\n\n', output)


if __name__ == '__main__':
    unittest.main()
