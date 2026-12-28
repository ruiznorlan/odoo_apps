// Copyright 2026 Norlan Ruiz
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t, loadLanguages } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { findUnknownField, getTexts } from "../../core/report_translations";

/** Writes the texts of the report in the other languages. */
export class TranslationDialog extends Component {
    static template = "emerald_reports.TranslationDialog";
    static components = { Dialog };

    props = useProps({
        close: t.function(),
        design: t.object(),
    });

    setup() {
        const definition = JSON.parse(this.props.design.serialize());
        const translations = definition.translations || {};
        this.texts = getTexts(definition);
        this.state = proxy({ lang: "", translations, error: "" });

        const orm = useService("orm");
        onWillStart(async () => {
            this.languages = [...(await loadLanguages(orm))];
            const codes = this.languages.map(([code]) => code);
            // The ones of an imported report could be missing here
            this.languages.push(...Object.keys(translations).filter((code) => !codes.includes(code)).map((code) => [code, code]));
            // The one in which it is written. The reports of previous versions do not tell it
            const current = definition.lang || user.lang.replace("-", "_");
            this.state.lang =
                Object.keys(translations)[0] || codes.find((code) => code !== current) || codes[0];
        });
    }

    getCount(lang) {
        const texts = this.state.translations[lang] || {};
        return this.texts.filter((text) => texts[text]?.trim()).length;
    }

    getTranslation(text) {
        return this.state.translations[this.state.lang]?.[text] || "";
    }

    onInput(text, ev) {
        const { lang, translations } = this.state;
        translations[lang] ||= {};
        translations[lang][text] = ev.target.value;
    }

    onClickSave() {
        const result = {};
        for (const [lang, texts] of Object.entries(this.state.translations)) {
            const entries = this.texts.filter((text) => texts[text]?.trim()).map((text) => [text, texts[text]]);
            for (const [text, translation] of entries) {
                const field = findUnknownField(text, translation);
                if (field) {
                    this.state.lang = lang;
                    this.state.error = _t("The translation of “%(text)s” uses {%(field)s}, that the original text does not have.", { text, field });
                    return;
                }
            }
            if (entries.length) {
                result[lang] = Object.fromEntries(entries);
            }
        }
        this.props.design.state.definition.translations = result;
        this.props.close();
    }
}
