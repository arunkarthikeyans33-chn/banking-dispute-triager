from guardrails.pii.redactor import redact_pii


def test_redacts_banking_identifiers_without_corrupting_context():
    result = redact_pii(
        "My account balance is low. Account number: 12345678, email me at a@example.com."
    )
    assert "[BANK_ACCOUNT_1]" in result.redacted_text
    assert "account balance" in result.redacted_text.lower()
    assert "a@example.com" not in result.redacted_text


def test_card_requires_luhn():
    result = redact_pii("Card 4111 1111 1111 1111 was charged $20.")
    assert "[CARD_1]" in result.redacted_text
    assert "4111" not in result.redacted_text
    near_miss = redact_pii("Reference 4111 1111 1111 1112.")
    assert "4111 1111 1111 1112" in near_miss.redacted_text


def test_repeated_values_share_a_stable_token():
    result = redact_pii("Email a@example.com and confirm a@example.com.")
    assert result.redacted_text.count("[EMAIL_1]") == 2
    assert result.redacted_text.count("a@example.com") == 0


def test_credentials_are_marked():
    result = redact_pii("My OTP is 842991 and password: hunter2")
    assert result.credential_exposure
    assert "CREDENTIAL" in result.detected_entity_types


def test_contextual_bank_fields_are_masked():
    result = redact_pii(
        "accoun number 1111199999, mobile number :11188833 and SSN -0911233333"
    )
    assert "BANK_ACCOUNT" in result.detected_entity_types
    assert "PHONE" in result.detected_entity_types
    assert "SSN" in result.detected_entity_types
    assert "1111199999" not in result.redacted_text


def test_dob_is_not_mistaken_for_sort_code():
    result = redact_pii("Please contact me. DOB: 12-34-56 and my email is a@example.com.")
    assert "SORT_CODE" not in result.detected_entity_types
    assert "[DOB_1]" in result.redacted_text


def test_contextual_mobile_and_ssn_win_over_generic_digit_patterns():
    result = redact_pii(
        "Mobile number is 9999199999. Merchant: AK Supermarket. SSN: 00011-333111."
    )
    assert "PHONE" in result.detected_entity_types
    assert "SSN" in result.detected_entity_types
    assert "9999199999" not in result.redacted_text
    assert "00011-333111" not in result.redacted_text
