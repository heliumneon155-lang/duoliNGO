import urllib.request
import json
import time

BASE_URL = "http://localhost:8080"

def post_json(endpoint, data):
    req = urllib.request.Request(
        f"{BASE_URL}{endpoint}",
        data=json.dumps(data).encode('utf-8'),
        headers={'Content-Type': 'application/json'}
    )
    with urllib.request.urlopen(req) as response:
        return json.loads(response.read().decode('utf-8'))

def get_json(endpoint):
    req = urllib.request.Request(f"{BASE_URL}{endpoint}")
    with urllib.request.urlopen(req) as response:
        return json.loads(response.read().decode('utf-8'))

def run_e2e_test():
    print("[1] Starting automated test suite...")

    # Step 0: Check supported languages endpoint
    langs_resp = get_json("/api/languages")
    supported = langs_resp.get("languages", [])
    assert len(supported) == 36, f"Expected 36 languages, got {len(supported)}"
    assert "ru" in supported and "es" in supported, "Expected Russian and Spanish support"
    print(f" -> Verified {len(supported)} supported national languages (including ru, es).")

    # Step 1: Start a candidate session (Russian)
    start_resp = post_json("/api/session/start", {"candidate_name": "Test Candidate Alpha", "language": "ru"})
    session_id = start_resp["session_id"]
    assert start_resp["language"] == "ru", "Expected language 'ru'"
    print(f" -> Session created: {session_id} (lang={start_resp['language']})")

    # Step 2: Fetch first question in English, then verify all 35 non-English languages
    q_en = get_json(f"/api/session/{session_id}/question?lang=en")
    assert not q_en["completed"], "Expected active question"
    assert q_en["language"] == "en"
    print(f" -> Question 1 (EN): '{q_en['question'][:50]}...'")

    for lang_code in [c for c in supported if c != "en"]:
        q_loc = get_json(f"/api/session/{session_id}/question?lang={lang_code}")
        assert q_loc["language"] == lang_code, f"Expected language {lang_code}"
        assert q_loc["question"] != q_en["question"], f"Expected translated question for {lang_code}"
        assert len(q_loc["options"]) == 4, f"Expected 4 options for {lang_code}"
    print(f" -> Multi-language question localization verified for all {len(supported)} languages.")

    # Verify fallback to 'en' on unsupported language and 'tl' alias for 'fil'
    q_fallback = get_json(f"/api/session/{session_id}/question?lang=xx")
    assert q_fallback["language"] == "en", "Expected fallback to 'en'"
    q_fil = get_json(f"/api/session/{session_id}/question?lang=fil")
    assert q_fil["language"] == "tl", "Expected 'fil' alias to resolve to 'tl'"

    # Step 3: Stream telemetry events
    print(" -> Simulating telemetry incidents (blur, visibilitychange, shortcut)...")
    post_json("/api/session/telemetry", {
        "session_id": session_id,
        "event_type": "visibility_hidden",
        "details": "User switched tabs away from test."
    })
    post_json("/api/session/telemetry", {
        "session_id": session_id,
        "event_type": "blur",
        "details": "Focus lost to external window."
    })
    post_json("/api/session/telemetry", {
        "session_id": session_id,
        "event_type": "dev_tools_key",
        "details": "F12 key pressed."
    })

    # Step 4: Submit answers (including rapid answers to trigger velocity penalty)
    print(" -> Submitting question responses...")
    time.sleep(1.0)
    post_json("/api/session/submit", {"session_id": session_id, "selected_option": 0})

    for _ in range(3):
        get_json(f"/api/session/{session_id}/question")
        post_json("/api/session/submit", {"session_id": session_id, "selected_option": 1})

    # Step 5: Conclude exam
    finish_resp = post_json("/api/session/finish", {"session_id": session_id})
    risk_score = finish_resp["risk_score"]
    print(f" -> Exam completed. Calculated Risk Score: {risk_score}%")
    assert risk_score > 0, "Risk score should reflect recorded telemetry anomalies"

    # Step 6: Proctor review workflow
    proctor_list = get_json("/api/proctor/sessions")
    matching = [s for s in proctor_list["sessions"] if s["session_id"] == session_id]
    assert matching, "Session must appear in proctor dashboard"
    assert "language" in matching[0], "Session record must include language"
    print(" -> Verified session visible in proctor dashboard.")

    audit_detail = get_json(f"/api/proctor/session/{session_id}")
    assert len(audit_detail["events"]) >= 3, "All telemetry events must be persisted in audit trail"
    print(f" -> Audit log verified: {len(audit_detail['events'])} incidents chronologically recorded.")

    # Step 7: Proctor assigns decision
    decision_resp = post_json(f"/api/proctor/session/{session_id}/review", {
        "decision": "flagged",
        "notes": "Candidate experienced multiple focus shifts and DevTools shortcut attempts."
    })
    assert decision_resp["success"], "Review decision must be committed"
    print(f" -> Proctor decision updated to: '{decision_resp['proctor_status']}'.")

    print("\n✅ ALL INTEGRATION, 36-LANGUAGE & AUDIT TESTS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    run_e2e_test()
