from datetime import timedelta

from django.utils import timezone

from communities.models import Challenge, ChallengeSuggestion
from core.testing import make_friends
from notifications.models import Notification

from .test_communities import CommunityBase


class SuggestionTests(CommunityBase):
    def payload(self, **over):
        today = timezone.localdate()
        data = {'name': '50 km juntos', 'description': 'Caminhadas', 'metric': 'distance_km', 'goal': '50',
                'starts_on': str(today), 'ends_on': str(today + timedelta(days=30))}
        data.update(over)
        return data

    def suggest(self, user, **over):
        self.login(user)
        return self.client.post(self.url('suggestions', self.community.pk), self.payload(**over), format='json')

    def review(self, user, sid, action, data=None):
        self.login(user)
        return self.client.post(self.url('suggestion-review', sid, action), data or {}, format='json')

    def test_qualquer_membro_sugere_e_fica_pendente_sem_virar_desafio(self):
        res = self.suggest(self.member)
        self.assertEqual((res.status_code, res.data['status']), (201, 'pendente'))
        self.assertEqual(Challenge.objects.count(), 0)
        n = Notification.objects.get(user=self.leader)
        self.assertEqual(n.kind, 'challenge_suggested')
        self.assertEqual(self.suggest(self.mod).status_code, 201)
        self.assertEqual(self.suggest(self.outsider).status_code, 403)

    def test_validacoes_iguais_as_do_desafio(self):
        self.assertEqual(self.suggest(self.member, goal='0').status_code, 400)
        self.assertEqual(self.suggest(self.member, metric='x').status_code, 400)
        today = timezone.localdate()
        self.assertEqual(self.suggest(self.member, ends_on=str(today - timedelta(days=1))).status_code, 400)

    def test_visibilidade_lider_ve_todas_membro_so_as_suas(self):
        self.suggest(self.member, name='Da Mia'); self.suggest(self.mod, name='Do Moe')
        names = lambda u: sorted(s['name'] for s in (self.login(u) or self.client.get(self.url('suggestions', self.community.pk)).data))
        self.assertEqual(names(self.leader), ['Da Mia', 'Do Moe'])
        self.assertEqual(names(self.member), ['Da Mia'])
        self.login(self.outsider)
        self.assertEqual(self.client.get(self.url('suggestions', self.community.pk)).status_code, 403)

    def test_so_o_lider_aprova_e_registra_quem_sugeriu_e_aprovou(self):
        sid = self.suggest(self.member).data['id']
        self.assertEqual(self.review(self.mod, sid, 'approve').status_code, 403)   # moderador NÃO aprova
        self.assertEqual(self.review(self.member, sid, 'approve').status_code, 403)
        self.assertEqual(self.review(self.outsider, sid, 'approve').status_code, 403)
        self.assertEqual(Challenge.objects.count(), 0)
        res = self.review(self.leader, sid, 'approve')
        self.assertEqual((res.status_code, res.data['status']), (200, 'aprovada'))
        ch = Challenge.objects.get()
        self.assertEqual((ch.created_by, ch.approved_by, ch.name), (self.member, self.leader, '50 km juntos'))
        self.assertEqual(ChallengeSuggestion.objects.get().challenge, ch)
        self.assertEqual(Notification.objects.filter(user=self.member, kind='challenge_approved').count(), 1)
        # a notificação pendente do líder foi resolvida
        self.assertIsNotNone(Notification.objects.get(user=self.leader, kind='challenge_suggested').read_at)
        # aparece na lista de desafios
        self.login(self.member)
        self.assertEqual(len(self.client.get(self.url('challenges', self.community.pk)).data), 1)
        self.assertEqual(self.client.get(self.url('challenges', self.community.pk)).data[0]['approved_by']['name'], 'Lia')

    def test_recusa_com_motivo_notifica_e_nao_cria_desafio(self):
        sid = self.suggest(self.member).data['id']
        self.assertEqual(self.review(self.mod, sid, 'reject').status_code, 403)
        res = self.review(self.leader, sid, 'reject', {'reason': 'Meta alta demais'})
        self.assertEqual((res.status_code, res.data['status'], res.data['reject_reason']),
                         (200, 'recusada', 'Meta alta demais'))
        self.assertEqual(Challenge.objects.count(), 0)
        n = Notification.objects.get(user=self.member, kind='challenge_rejected')
        self.assertEqual(n.data['reason'], 'Meta alta demais')
        self.login(self.member)
        mine = self.client.get(self.url('suggestions', self.community.pk)).data
        self.assertEqual((mine[0]['status'], mine[0]['reject_reason']), ('recusada', 'Meta alta demais'))

    def test_recusa_sem_motivo_funciona(self):
        sid = self.suggest(self.member).data['id']
        self.assertEqual(self.review(self.leader, sid, 'reject').status_code, 200)

    def test_nao_avalia_duas_vezes_e_acao_invalida(self):
        sid = self.suggest(self.member).data['id']
        self.review(self.leader, sid, 'approve')
        self.assertEqual(self.review(self.leader, sid, 'approve').status_code, 409)
        self.assertEqual(self.review(self.leader, sid, 'reject').status_code, 409)
        self.assertEqual(Challenge.objects.count(), 1)
        self.assertEqual(self.review(self.leader, sid, 'apagar').status_code, 404)
        self.assertEqual(self.review(self.leader, 9999, 'approve').status_code, 404)

    def test_filtro_por_status(self):
        a = self.suggest(self.member, name='A').data['id']; self.suggest(self.member, name='B')
        self.review(self.leader, a, 'reject')
        self.login(self.leader)
        res = self.client.get(self.url('suggestions', self.community.pk) + '?status=pendente')
        self.assertEqual([s['name'] for s in res.data], ['B'])
