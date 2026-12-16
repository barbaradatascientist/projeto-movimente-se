from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from communities.models import Community, Membership
from core.testing import BaseAPITest, make_friends, make_trail
from notifications.models import Notification
from trails.models import ActivityInvitation, Enrollment, Trail


class StatusTests(BaseAPITest):
    def setUp(self):
        self.guia = self.make_user('Guia')
        self.ana = self.make_user('Ana')

    def test_cancelar_so_o_organizador_e_bloqueia_inscricao(self):
        t = make_trail(self.guia)
        self.login(self.ana)
        self.assertEqual(self.client.post(reverse('trails:cancel', args=[t.pk])).status_code, 403)
        self.login(self.guia)
        res = self.client.post(reverse('trails:cancel', args=[t.pk]))
        self.assertEqual((res.status_code, res.data['status']), (200, 'cancelada'))
        self.assertEqual(self.client.post(reverse('trails:cancel', args=[t.pk])).status_code, 409)
        self.login(self.ana)
        self.assertEqual(self.client.post(reverse('trails:enroll', args=[t.pk])).status_code, 400)
        # some da listagem padrão, mas aparece com include_past
        self.assertEqual(self.client.get(reverse('trails:list-create')).data['count'], 0)
        self.assertEqual(self.client.get(reverse('trails:list-create') + '?include_past=true').data['count'], 1)

    def test_realizada_exige_que_tenha_comecado(self):
        self.login(self.guia)
        futura = make_trail(self.guia)
        self.assertEqual(self.client.post(reverse('trails:complete', args=[futura.pk])).status_code, 400)
        passada = make_trail(self.guia, starts_at=timezone.now() - timedelta(hours=2))
        res = self.client.post(reverse('trails:complete', args=[passada.pk]))
        self.assertEqual((res.status_code, res.data['status']), (200, 'realizada'))
        self.assertEqual(self.client.post(reverse('trails:complete', args=[passada.pk])).status_code, 409)

    def test_nao_edita_atividade_encerrada(self):
        t = make_trail(self.guia, status='cancelada')
        self.login(self.guia)
        res = self.client.patch(reverse('trails:detail', args=[t.pk]), {'name': 'x'}, format='json')
        self.assertEqual(res.status_code, 400)


class InviteTests(BaseAPITest):
    def setUp(self):
        self.guia = self.make_user('Guia')
        self.ana = self.make_user('Ana')        # amiga do guia
        self.beto = self.make_user('Beto')      # amigo do guia, fora da comunidade
        self.cris = self.make_user('Cris')      # não é amiga
        for u in (self.ana, self.beto):
            make_friends(self.guia, u)
        self.com = Community.objects.create(name='Clube', created_by=self.guia)
        Membership.objects.create(community=self.com, user=self.guia, role='leader')
        Membership.objects.create(community=self.com, user=self.ana)

    def invite(self, trail, who, user=None):
        self.login(user or self.guia)
        return self.client.post(reverse('trails:invitations', args=[trail.pk]), {'user_id': who.id}, format='json')

    def test_publica_convida_qualquer_amigo_sem_inscrever(self):
        t = make_trail(self.guia)
        self.assertEqual(self.invite(t, self.beto).status_code, 201)
        self.assertEqual(Enrollment.objects.count(), 0)   # convite NÃO inscreve
        n = Notification.objects.get(user=self.beto)
        self.assertEqual((n.kind, n.data['trail_id']), ('activity_invite', t.pk))
        self.assertEqual(self.invite(t, self.beto).status_code, 409)    # duplicado
        self.assertEqual(ActivityInvitation.objects.count(), 1)

    def test_nao_convida_quem_nao_e_amigo(self):
        t = make_trail(self.guia)
        self.assertEqual(self.invite(t, self.cris).status_code, 403)
        self.assertEqual(self.invite(t, self.guia).status_code, 403)

    def test_exclusiva_so_amigos_membros(self):
        t = make_trail(self.guia, visibility='comunidade', community=self.com)
        self.assertEqual(self.invite(t, self.beto).status_code, 403)    # amigo, mas fora da comunidade
        self.assertEqual(self.invite(t, self.ana).status_code, 201)
        self.assertFalse(Notification.objects.filter(user=self.beto).exists())

    def test_lista_de_convidaveis_explica_o_motivo(self):
        t = make_trail(self.guia, visibility='comunidade', community=self.com)
        self.login(self.guia)
        rows = {r['name']: r for r in self.client.get(reverse('trails:invitable-friends', args=[t.pk])).data}
        self.assertTrue(rows['Ana']['can_invite'])
        self.assertEqual(rows['Beto']['reason'], 'Não é membro da comunidade.')

    def test_nao_convida_inscrito_nem_atividade_encerrada(self):
        t = make_trail(self.guia)
        Enrollment.objects.create(trail=t, user=self.ana)
        self.assertEqual(self.invite(t, self.ana).status_code, 409)
        t.status = 'cancelada'; t.save()
        self.assertEqual(self.invite(t, self.beto).status_code, 400)

    def test_amigo_convidado_de_exclusiva_nao_acessa_se_nao_for_membro(self):
        t = make_trail(self.guia, visibility='comunidade', community=self.com)
        self.login(self.beto)
        self.assertEqual(self.client.get(reverse('trails:detail', args=[t.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('trails:enroll', args=[t.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('trails:invitations', args=[t.pk]), {'user_id': self.guia.id},
                                          format='json').status_code, 404)

    def test_convite_exige_login(self):
        t = make_trail(self.guia)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.post(reverse('trails:invitations', args=[t.pk]), {}, format='json').status_code, 403)
