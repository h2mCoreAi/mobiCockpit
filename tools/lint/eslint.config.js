// Rules for the page script (tests/test_page_lint.py feeds it in). Only slips that break something: no style rules.
import globals from "globals";

// lastSetup: the page sets it as window.lastSetup.
export default [{
  languageOptions: { ecmaVersion: "latest", sourceType: "script", globals: { ...globals.browser, lastSetup: "readonly" } },
  linterOptions: { reportUnusedDisableDirectives: "off" },
  rules: {
    "no-undef": "error",
    "no-redeclare": ["error", { builtinGlobals: false }],
    "no-const-assign": "error",
    "no-func-assign": "error",
    "no-dupe-keys": "error",
    "no-dupe-else-if": "error",
    "no-duplicate-case": "error",
    "no-self-assign": "error",
    "no-self-compare": "error",
    "no-unreachable": "error",
    "no-unsafe-negation": "error",
    "use-isnan": "error",
    "valid-typeof": "error",
  },
}];
