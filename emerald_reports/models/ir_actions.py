# Copyright 2026 Norlan Ruiz
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class IrActionsActions(models.Model):
    _inherit = 'ir.actions.actions'

    def get_bindings(self, model_name):
        """ Hide from the Print menu the reports that the user cannot open, as those of other companies. """
        result = super().get_bindings(model_name)
        actions = result.get('report')
        if not actions:
            return result
        reports_sudo = self.env['emerald.report'].sudo().search_fetch(
            [('print_action_id', 'in', [action['id'] for action in actions])], ['print_action_id'],
        )
        allowed = reports_sudo.sudo(False)._filtered_access('read')
        hidden_ids = (reports_sudo - allowed.sudo()).print_action_id.ids
        if hidden_ids:
            result['report'] = [action for action in actions if action['id'] not in hidden_ids]
        return result
