# The company-data action: a check that refuses company data in a repository

- **Date:** 2027-01-02
- **Status:** implemented and tested here; no repository calls it yet
- **Decision record:** [ADR-0003](../adr/0003-a-shared-check-refuses-company-data.md)
- **Code:** [`actions/company-data/company_data.py`](../../actions/company-data/company_data.py); tests in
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
- A data file (an export, workbook, document, database or archive, told by its extension) passes only with exactly the
  content on the list.
  `tests/test_company_data.py::test_a_data_file_that_is_not_on_the_list_is_refused`,
  `tests/test_company_data.py::test_a_data_file_passes_with_exactly_the_content_on_the_list`,
  `tests/test_company_data.py::test_a_listed_file_with_other_content_is_refused`
- An audit file (XAF), told by its root element under any name, passes only when it is on the list. Source that mentions
  the tag is not one.
  `tests/test_company_data.py::test_an_audit_file_is_refused_under_any_name`,
  `tests/test_company_data.py::test_an_audit_file_passes_when_it_is_on_the_list`,
  `tests/test_company_data.py::test_source_that_mentions_the_audit_file_tag_passes`
- A Dutch IBAN with a right check number passes only when its file is on the list, also after an escaped line break.
  `tests/test_company_data.py::test_a_valid_iban_is_refused_with_its_line`,
  `tests/test_company_data.py::test_a_valid_iban_after_an_escaped_line_break_is_refused`,
  `tests/test_company_data.py::test_an_iban_with_a_wrong_check_number_passes`,
  `tests/test_company_data.py::test_a_valid_iban_passes_when_the_file_is_on_the_list`
- A temporary exception covers every rule for exactly one content, and every run shows it as a warning with its issue.
  `tests/test_company_data.py::test_an_exception_passes_with_a_warning_that_names_its_issue`,
  `tests/test_company_data.py::test_an_exception_does_not_hold_for_other_content`
- A missing or invalid list fails the check.
  `tests/test_company_data.py::test_a_missing_list_is_refused`,
  `tests/test_company_data.py::test_an_invalid_list_is_refused_without_repeating_it`
- It reads what git's index holds, not the working tree.
  `tests/test_company_data.py::test_what_git_has_staged_is_read_and_not_the_working_tree`
- It fails when git cannot list the files, or lists none.
  `tests/test_company_data.py::test_a_folder_that_is_not_a_repository_is_refused`,
  `tests/test_company_data.py::test_a_repository_with_nothing_tracked_is_refused`
- The output names the file, the line and the rule, never what was found: also not for an invalid list or an unexpected
  error, and a path cannot write a workflow command of its own.
  `tests/test_company_data.py::test_a_valid_iban_is_refused_with_its_line`,
  `tests/test_company_data.py::test_an_invalid_list_is_refused_without_repeating_it`,
  `tests/test_company_data.py::test_an_unexpected_error_is_refused_without_its_text`,
  `tests/test_company_data.py::test_a_path_cannot_write_a_workflow_command_of_its_own`

## Not covered

- A company's name in ordinary text, in a comment of a register, or in code that is not a register.
- Images, and what is inside an approved data file or an archive.
- A Dutch IBAN in lower case, and IBANs of other countries.
- Anything before the push: the check runs on the pull request.
