# The company-data action: a check that refuses company data in a repository

- **Date:** 2027-01-02
- **Status:** implemented and tested here; no repository calls it yet
- **Decision record:** [ADR-0003](../adr/0003-a-shared-check-refuses-company-data.md)
- **Code:** [`actions/company-data/company_data.py`](../../actions/company-data/company_data.py),
  [`action.yml`](../../actions/company-data/action.yml); tests in
  [`tests/test_company_data.py`](../../tests/test_company_data.py)
- **Related:** [security actions](security-actions.md), which finds secrets

## Goal

Company data stays in the data folder, never in a repository. gitleaks finds secrets only; this check finds the exports,
audit files, registers and bank accounts that it passes.

## The list, `.company-data.toml`

Each repository keeps one at its root. It never holds the name of a real company.

```toml
made_up_companies = ["EXAMPLE"] # required; may be empty

[[approved]] # a file that was looked at and may stay
path = "docs/prices.csv"
sha256 = "<the SHA-256 of its content>"
reason = "invented prices"

[[exception]] # a file that has to go, and the issue that ends it
path = "fixtures/old.csv"
sha256 = "<the SHA-256 of its content>"
issue = "owner/repository#1"
```

The SHA-256 is that of the content git holds: `git show :<path> | shasum -a 256`.

## Behaviour

- A repository without company data passes. The check counts the files it read.
  `tests/test_company_data.py::test_a_repository_without_company_data_passes`
- A data file (an export, workbook, document, database or archive, told by its extension; `DATA_FILE` in the script has
  the whole list) passes only with exactly the content on the list.
  `tests/test_company_data.py::test_a_data_file_that_is_not_on_the_list_is_refused`,
  `tests/test_company_data.py::test_a_data_file_passes_with_exactly_the_content_on_the_list`,
  `tests/test_company_data.py::test_a_listed_file_with_other_content_is_refused`
- An audit file (XAF), told by its root element under any name, behind any prolog (a DOCTYPE with an internal subset
  included) or any prefix, passes only when it is on the list. Source that mentions the tag is not one.
  `tests/test_company_data.py::test_an_audit_file_is_refused_under_any_name`,
  `tests/test_company_data.py::test_an_audit_file_behind_a_doctype_with_an_internal_subset_is_refused`,
  `tests/test_company_data.py::test_an_audit_file_with_a_prefixed_root_is_refused`,
  `tests/test_company_data.py::test_an_audit_file_passes_when_it_is_on_the_list`,
  `tests/test_company_data.py::test_a_listed_audit_file_with_other_content_is_refused`,
  `tests/test_company_data.py::test_source_that_mentions_the_audit_file_tag_passes`
- A valid Dutch IBAN, with up to three spaces, no-break spaces or tabs between its characters, after an escaped line
  break or tab, or attached to a word, passes only when its file is on the list. One digit more is not an IBAN.
  `tests/test_company_data.py::test_an_iban_with_up_to_three_spaces_tabs_or_no_break_spaces_is_refused`,
  `tests/test_company_data.py::test_an_iban_with_one_digit_more_passes`,
  `tests/test_company_data.py::test_a_valid_iban_is_refused_with_its_line`,
  `tests/test_company_data.py::test_a_valid_iban_after_an_escaped_line_break_is_refused`,
  `tests/test_company_data.py::test_an_iban_with_a_wrong_check_number_passes`,
  `tests/test_company_data.py::test_a_valid_iban_passes_when_the_file_is_on_the_list`,
  `tests/test_company_data.py::test_a_listed_iban_file_with_other_content_is_refused`
- A company register passes only when every company in it is in `made_up_companies`, by exactly that name. A TOML
  register has at least two kinds of its tables (policy, objective, risk, appetite, control, assessment, acceptance,
  indicator, procedure) and an entity, under any file name. A TOML document is judged by its parsed content, where the
  `entity` values and the top-level `[scale.<company>]` names are checked, and by the patterns below.
  `tests/test_company_data.py::test_a_register_for_an_unlisted_company_is_refused_under_any_name`,
  `tests/test_company_data.py::test_a_register_for_made_up_companies_passes`,
  `tests/test_company_data.py::test_a_company_passes_only_under_exactly_its_listed_name`,
  `tests/test_company_data.py::test_one_kind_of_table_or_no_entity_is_not_a_register`,
  `tests/test_company_data.py::test_an_empty_entity_in_a_register_is_refused_once_without_a_line`
- The patterns apply to TOML files too, comments included, so a commented-out table header or `entity = "…"` counts.
  `tests/test_company_data.py::test_a_commented_out_entry_in_a_toml_register_is_refused_with_its_line`
- A register that the patterns do not see in TOML (quoted table names, inline arrays, a TOML escape in a name,
  a quote in a name, a triple-quoted string, an integer or empty entity) is refused, and its one finding has no line.
  `tests/test_company_data.py::test_a_toml_register_the_patterns_do_not_see_is_refused_without_a_line`
- Inside code, a register is found by its patterns, including one held as an escaped string. Its quotes may be written
  as `\"`, `\'`, `\u0022` or `\u0027`, and its findings name the line of the string. A string that starts with a scale
  header is refused too. Code that reads registers, or holds one for listed companies, passes when it has no quote
  directly after `entity =` or `[scale.` but those around a listed or an empty name.
  `tests/test_company_data.py::test_a_register_inside_a_string_in_code_is_refused`,
  `tests/test_company_data.py::test_a_register_in_code_with_quotes_written_as_unicode_escapes_is_refused`,
  `tests/test_company_data.py::test_a_register_in_code_with_single_quotes_written_as_escapes_is_refused`,
  `tests/test_company_data.py::test_a_register_in_code_whose_string_starts_with_a_scale_header_is_refused`,
  `tests/test_company_data.py::test_code_that_reads_a_register_for_a_listed_company_passes`,
  `tests/test_company_data.py::test_code_that_writes_a_name_with_json_dumps_passes`
- In a register, in code or in a TOML file, a name that does not end on its line (an escaped tab or line break inside
  it, an opening `'''` or `"""`, or a quoted scale name split the same way) is refused with the line, and the message
  says to write it on one line; a line that also names an unlisted company gives only that finding. A TOML file's
  `entity = """` with its name on the next line is one. A quote directly after `entity =` counts as an opening quote,
  also when it closes the code's own string. So code that only reads or writes registers can be refused. The form
  `f'entity = {json.dumps(name)}'` passes; `'entity = ' + json.dumps(name)` does not.
  `tests/test_company_data.py::test_a_name_in_code_that_does_not_end_on_its_line_is_refused_with_its_line`,
  `tests/test_company_data.py::test_a_toml_name_on_the_line_after_the_quotes_is_refused_with_its_line`,
  `tests/test_company_data.py::test_a_register_in_code_with_an_escaped_tab_in_an_entity_is_refused`,
  `tests/test_company_data.py::test_code_with_a_quote_directly_after_entity_is_refused_with_the_second_rule`,
  `tests/test_company_data.py::test_a_line_with_an_unlisted_name_and_an_unended_one_gives_only_the_first_rule`,
  `tests/test_company_data.py::test_code_that_writes_a_name_with_json_dumps_passes`
- A file nested too deeply for the TOML parser is refused, without a line; the other files are still checked.
  `tests/test_company_data.py::test_a_file_nested_too_deeply_is_refused_and_the_other_files_are_checked`
- A `scale` key inside a table of a TOML register (such as a risk's `scale = {...}`) is not a company scale.
  `tests/test_company_data.py::test_a_scale_key_inside_a_risk_is_not_a_company_scale`
- The companies that name a register's top-level `[scale.<company>]` tables count too: in TOML at the document's top
  level, in code with any quoting; a name without quotes counts only before a `.` or a `]`. A listed company's scale
  passes.
  `tests/test_company_data.py::test_the_companies_of_a_register_s_scales_count_too`,
  `tests/test_company_data.py::test_an_unlisted_company_that_only_a_scale_names_is_refused_with_its_line`,
  `tests/test_company_data.py::test_a_listed_company_in_a_scale_passes`,
  `tests/test_company_data.py::test_a_scale_name_without_quotes_counts_only_before_a_dot_or_a_bracket`
- Approving a file does not approve a register in it; a temporary exception covers one.
  `tests/test_company_data.py::test_an_approved_file_may_still_not_hold_a_register`,
  `tests/test_company_data.py::test_an_exception_covers_a_register`
- A temporary exception covers every rule for exactly one content (a data file, an audit file, an IBAN file or a
  register), and every run shows it as a warning with its issue. While the file has that content, the last line of a
  passing run ends in "apart from the exceptions above".
  `tests/test_company_data.py::test_an_exception_passes_with_a_warning_that_names_its_issue`,
  `tests/test_company_data.py::test_an_exception_does_not_hold_for_other_content`,
  `tests/test_company_data.py::test_an_exception_covers_a_register`,
  `tests/test_company_data.py::test_the_last_line_says_when_an_active_exception_was_left_out`
- A missing or invalid list fails the check.
  `tests/test_company_data.py::test_a_missing_list_is_refused`,
  `tests/test_company_data.py::test_an_invalid_list_is_refused_without_repeating_it`
- It reads what git's index holds, not the working tree.
  `tests/test_company_data.py::test_what_git_has_staged_is_read_and_not_the_working_tree`
- A tracked file that git cannot read in full (a truncated object, or git that fails while it reads) fails the check,
  and the check does not pass a part of a file.
  `tests/test_company_data.py::test_a_tracked_file_that_git_cannot_read_in_full_is_refused`,
  `tests/test_company_data.py::test_a_git_that_fails_after_it_read_a_file_is_refused`
- The folder to check must be the top of a repository. A subfolder is refused, because the files above it
  would go unchecked.
  `tests/test_company_data.py::test_a_subfolder_is_refused_as_the_root`
- It fails when git cannot list the files, or lists none.
  `tests/test_company_data.py::test_a_folder_that_is_not_a_repository_is_refused`,
  `tests/test_company_data.py::test_a_repository_with_nothing_tracked_is_refused`
- A long run of backslashes, of spaces in a scale header or of unclosed comment openings is checked in linear time,
  so a file cannot stall the check.
  `tests/test_company_data.py::test_a_backslash_run_does_not_make_the_check_quadratic`,
  `tests/test_company_data.py::test_a_scale_header_with_twenty_thousand_spaces_is_checked_in_linear_time`,
  `tests/test_company_data.py::test_a_run_of_unclosed_comment_openings_is_checked_in_linear_time`
- The output names the file, the line and the rule, never what was found: also not for an invalid list or an unexpected
  error, and a path cannot write a workflow command of its own.
  `tests/test_company_data.py::test_a_valid_iban_is_refused_with_its_line`,
  `tests/test_company_data.py::test_an_invalid_list_is_refused_without_repeating_it`,
  `tests/test_company_data.py::test_an_unexpected_error_is_refused_without_its_text`,
  `tests/test_company_data.py::test_a_path_cannot_write_a_workflow_command_of_its_own`
- After the findings, the closing text says where the data belongs, that pushed data is an incident, and how made-up
  data is listed.
  `tests/test_company_data.py::test_the_closing_text_says_where_the_data_goes_and_how_made_up_data_is_listed`
- The action runs the script on its `path` input (default: the workspace) with a Python 3.14 of its own. The caller's
  later steps keep theirs, and nothing in the checked repository is imported.
  `tests/test_company_data.py::test_the_action_runs_the_script_on_the_path_input_with_its_own_python`

## Not covered

- A company's name in ordinary text, in code that is not a register, or in a comment of a register that is not written
  as `entity = "…"`.
- In code or in a TOML comment, a scale header that does not start a line or a string, such as one behind a comment
  mark.
- Images, and what is inside an approved data file or an archive.
- An IBAN with other separators (dots, hyphens), or split over two lines.
- A scale that is not at a document's top level.
- A register inside code that writes its table names in quotes, its tables as inline arrays, or a quote inside a
  company's name; a register in a format other than TOML.
- A Dutch IBAN in lower case, and IBANs of other countries.
- Text in UTF-16 without a byte order mark, or in UTF-32. Such a file is read as UTF-8 with replacement characters.
- What is inside a submodule.
- The content of a Git LFS file: git holds only the pointer.
- Data that an earlier commit added and a later one removed: only the checked-out index is read.
- Anything before the push: the check runs on the pull request.
