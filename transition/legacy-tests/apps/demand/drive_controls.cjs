// Execute the rendered first-party handoff script in a minimal DOM/clipboard harness.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const { test } = require("node:test");

const script = fs.readFileSync(0, "utf8");
const promptText = "Exact reviewed handoff\nNo submission is implied.";

function setup(clipboard) {
    const handlers = {};
    let selected = false;
    let focused = false;
    const elements = {
        "drive-prompt": {
            value: promptText,
            focus() { focused = true; },
            select() { selected = true; },
        },
        "drive-feedback": { textContent: "" },
        "drive-launch": {
            addEventListener(type, cb) { handlers.launch = cb; },
        },
        "drive-copy": {
            disabled: true,
            addEventListener(type, cb) { handlers.copy = cb; },
        },
    };
    vm.runInNewContext(script, {
        document: { getElementById(id) { return elements[id]; } },
        navigator: { clipboard },
    });
    assert.equal(elements["drive-copy"].disabled, false);
    const click = (kind) => {
        let prevented = false;
        handlers[kind]({ preventDefault() { prevented = true; } });
        assert.equal(prevented, false, "native launch navigation must remain enabled");
    };
    const status = () => elements["drive-feedback"].textContent;
    return { click, status, selected: () => selected, focused: () => focused };
}

const settle = () => new Promise(resolve => setImmediate(resolve));

test("copy and native launch request the exact prompt during each click", async () => {
    const writes = [];
    const view = setup({ writeText(value) { writes.push(value); return Promise.resolve(); } });
    view.click("copy");
    assert.deepEqual(writes, [promptText]);
    await settle();
    assert.match(view.status(), /Prompt copied/);
    view.click("launch");
    assert.deepEqual(writes, [promptText, promptText]);
    await settle();
    assert.match(view.status(), /Prompt copied/);
    assert.match(view.status(), /Nothing was submitted/);
});

test("missing clipboard selects the visible prompt and preserves native launch", () => {
    const view = setup(undefined);
    view.click("launch");
    assert.equal(view.focused(), true);
    assert.equal(view.selected(), true);
    assert.match(view.status(), /Clipboard unavailable/);
    assert.match(view.status(), /Open chat/);
    assert.doesNotMatch(view.status(), /Prompt copied/);
});

test("denied clipboard reports failure, not success", async () => {
    const view = setup({ writeText() { return Promise.reject(new Error("denied")); } });
    view.click("copy");
    await settle();
    assert.equal(view.selected(), true);
    assert.match(view.status(), /Clipboard unavailable/);
    assert.doesNotMatch(view.status(), /Prompt copied/);
});

test("synchronous clipboard error also preserves the fallback", () => {
    const view = setup({ writeText() { throw new Error("denied"); } });
    view.click("launch");
    assert.equal(view.selected(), true);
    assert.match(view.status(), /Clipboard unavailable/);
    assert.match(view.status(), /Nothing was submitted/);
});
