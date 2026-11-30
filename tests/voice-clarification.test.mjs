import assert from "node:assert/strict";
import { test } from "node:test";
import {
  customerClarificationAnswer,
  parseVoiceConfirmation,
  shouldAutoCommitVoiceDraft,
  shouldAutoAddNamedCustomer,
} from "../lib/wakeWord.ts";

const newCustomer = {
  status: "clarification",
  intent: { intent: "CREATE_SALE" },
  missing_fields: ["customer"],
  new_customer_name: "Ramesh Kumar",
};

test("voice yes or add accepts only the proposed new customer", () => {
  for (const phrase of [
    "Yes", "Confirm", "Add", "Add customer", "Add to Khata",
    "Yes, add Ramesh Kumar", "Hey VoiceLedger, yes, add Ramesh Kumar",
    "Hey VoiceLedger, yes", "हाँ", "சரி",
  ]) {
    assert.equal(customerClarificationAnswer(phrase, newCustomer), "Add customer Ramesh Kumar");
  }
  assert.equal(customerClarificationAnswer("Add customer Suresh", newCustomer), "Add customer Suresh");
});

test("cancel stays a cancellation, and ordinary clarifications stay ordinary", () => {
  for (const phrase of ["Cancel", "No.", "Hey VoiceLedger, cancel", "வேண்டாம்"]) {
    const answer = customerClarificationAnswer(phrase, newCustomer);
    const withoutWake = phrase.startsWith("Hey VoiceLedger") ? answer : phrase;
    assert.equal(parseVoiceConfirmation(withoutWake), "cancel");
  }
  assert.equal(customerClarificationAnswer("Cancel", newCustomer), "Cancel");
  assert.equal(customerClarificationAnswer("Ramesh", newCustomer), "Ramesh");
  assert.equal(customerClarificationAnswer("Yes", { ...newCustomer, new_customer_name: undefined }), "Yes");
  assert.equal(customerClarificationAnswer("Yes", { ...newCustomer, missing_fields: ["quantity"] }), "Yes");
  assert.equal(customerClarificationAnswer("Yes", { ...newCustomer, status: "draft" }), "Yes");
});

test("only complete transaction drafts auto-save, never reversals or missing details", () => {
  const preview = { draft_id: "draft-1", preview_hash: "hash-1" };
  assert.equal(shouldAutoCommitVoiceDraft({ status: "draft", preview }), true);
  assert.equal(shouldAutoCommitVoiceDraft({ status: "reversal_draft", preview }), false);
  assert.equal(shouldAutoCommitVoiceDraft({ status: "clarification", preview }), false);
  assert.equal(shouldAutoCommitVoiceDraft({ status: "draft", preview: { draft_id: "draft-1" } }), false);
});

test("only clearly named new sale customers are added without asking", () => {
  assert.equal(shouldAutoAddNamedCustomer(newCustomer), true);
  assert.equal(shouldAutoAddNamedCustomer({ ...newCustomer, missing_fields: ["customer-choice"] }), false);
  assert.equal(shouldAutoAddNamedCustomer({ ...newCustomer, new_customer_name: undefined }), false);
  assert.equal(shouldAutoAddNamedCustomer({ ...newCustomer, intent: { intent: "CREATE_PURCHASE" } }), false);
});
