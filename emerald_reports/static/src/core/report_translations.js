// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

/** Must match REFERENCE_RE in engine/references.py: an escaped brace, or a field between braces */
const REFERENCE_RE = /\{\{|\}\}|\{(:?)([A-Za-z_]\w*(?:\.\w+)*|[@#][A-Za-z]\w*|\?[A-Za-z]\w*(?:\.(?:from|to))?)\}/g;

/** Must match iter_texts in engine/definition.py */
function getAllTexts({ parameters = [], alerts = [], sections }) {
    return [
        ...sections.flatMap(({ elements }) => elements).flatMap(({ type, text, title, rows, values }) => {
            switch (type) {
                case "text":
                case "subreport":
                    return [text];
                case "chart":
                    return [title];
                case "crosstab":
                    return [...rows, ...values].map(({ label }) => label);
            }
            return [];
        }),
        ...parameters.flatMap(({ label, options = [] }) => [label, ...options.map((option) => option.label)]),
        ...alerts.flatMap(({ name, message }) => [name, message]),
    ];
}

/** Return the texts to translate, once each. The ones with only fields or numbers are the same in every language. */
export function getTexts(definition) {
    return [...new Set(getAllTexts(definition))].filter((text) => /\p{L}/u.test(text.replace(REFERENCE_RE, "")));
}

/** Return the fields and special fields of a text. */
function getFields(text) {
    return [...text.matchAll(REFERENCE_RE)].filter((match) => match[2]).map((match) => match[1] + match[2]);
}

/** Return the first field of a translation that its text does not have. */
export function findUnknownField(text, translation) {
    const fields = getFields(text);
    return getFields(translation).find((field) => !fields.includes(field));
}
