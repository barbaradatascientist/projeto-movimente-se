from django.urls import reverse

from core.testing import BaseAPITest, make_friends
from friends.models import FriendRequest, Friendship
from notifications.models import Notification


class FriendTests(BaseAPITest):
    def setUp(self):
        self.ana = self.make_user('Ana')
        self.beto = self.make_user('Beto')
        self.cris = self.make_user('Cris')

    def send(self, who, to):
        self.login(who)
        return self.client.post(reverse('friends:requests'), {'user_id': to.id}, format='json')

    def test_pesquisa_por_nome_e_email_sem_expor_email(self):
        self.login(self.ana)
        res = self.client.get(reverse('friends:user-search') + '?q=bet')
        self.assertEqual([u['name'] for u in res.data], ['Beto'])
        self.assertNotIn('email', res.data[0])
        self.assertEqual(res.data[0]['relation'], 'none')
        by_email = self.client.get(reverse('friends:user-search') + '?q=beto@t.com')
        self.assertEqual([u['name'] for u in by_email.data], ['Beto'])
        # e-mail só por correspondência exata (não permite descobrir e-mails por prefixo)
        self.assertEqual(self.client.get(reverse('friends:user-search') + '?q=beto@t').data, [])

    def test_pesquisa_exclui_a_si_mesmo_e_exige_2_letras(self):
        self.login(self.ana)
        self.assertEqual(self.client.get(reverse('friends:user-search') + '?q=ana').data, [])
        self.assertEqual(self.client.get(reverse('friends:user-search') + '?q=a').status_code, 400)

    def test_solicitacao_aceita_vira_amizade_nos_dois_lados(self):
        res = self.send(self.ana, self.beto)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(Notification.objects.filter(user=self.beto, kind='friend_request').count(), 1)
        self.login(self.beto)
        pend = self.client.get(reverse('friends:requests')).data
        self.assertEqual(len(pend), 1)
        ok = self.client.post(reverse('friends:request-action', args=[pend[0]['id'], 'accept']))
        self.assertEqual(ok.status_code, 200)
        self.assertEqual([f['name'] for f in self.client.get(reverse('friends:list')).data], ['Ana'])
        self.login(self.ana)
        self.assertEqual([f['name'] for f in self.client.get(reverse('friends:list')).data], ['Beto'])
        self.assertEqual(Friendship.objects.count(), 1)
        self.assertEqual(Notification.objects.filter(user=self.ana, kind='friend_accepted').count(), 1)
        # a notificação da solicitação foi marcada como lida
        self.assertFalse(Notification.objects.get(user=self.beto, kind='friend_request').read_at is None)

    def test_recusa_notifica_e_nao_cria_amizade(self):
        rid = self.send(self.ana, self.beto).data['id']
        self.login(self.beto)
        self.assertEqual(self.client.post(reverse('friends:request-action', args=[rid, 'decline'])).status_code, 200)
        self.assertEqual(Friendship.objects.count(), 0)
        self.assertEqual(Notification.objects.filter(user=self.ana, kind='friend_declined').count(), 1)

    def test_nao_envia_para_si_duplicada_nem_a_amigo(self):
        self.assertEqual(self.send(self.ana, self.ana).status_code, 400)
        self.assertEqual(self.send(self.ana, self.beto).status_code, 201)
        self.assertEqual(self.send(self.ana, self.beto).status_code, 409)
        self.assertEqual(self.send(self.beto, self.ana).status_code, 409)   # já recebeu uma dela
        self.assertEqual(FriendRequest.objects.count(), 1)
        make_friends(self.ana, self.cris)
        self.assertEqual(self.send(self.ana, self.cris).status_code, 409)
        self.assertEqual(self.send(self.ana, type('U', (), {'id': 9999})()).status_code, 404)

    def test_so_o_destinatario_responde(self):
        rid = self.send(self.ana, self.beto).data['id']
        for who in (self.ana, self.cris):
            self.login(who)
            self.assertEqual(self.client.post(reverse('friends:request-action', args=[rid, 'accept'])).status_code, 404)
        self.login(self.beto)
        self.client.post(reverse('friends:request-action', args=[rid, 'accept']))
        self.assertEqual(self.client.post(reverse('friends:request-action', args=[rid, 'accept'])).status_code, 409)

    def test_remetente_cancela(self):
        rid = self.send(self.ana, self.beto).data['id']
        self.assertEqual(self.client.post(reverse('friends:request-action', args=[rid, 'cancel'])).status_code, 200)
        self.assertEqual(self.client.get(reverse('friends:requests') + '?direction=sent').data, [])
        self.assertEqual(self.send(self.ana, self.beto).status_code, 201)   # pode enviar de novo

    def test_desfazer_amizade(self):
        make_friends(self.ana, self.beto)
        self.login(self.ana)
        self.assertEqual(self.client.delete(reverse('friends:detail', args=[self.beto.id])).status_code, 204)
        self.assertEqual(self.client.get(reverse('friends:list')).data, [])
        self.assertEqual(self.client.delete(reverse('friends:detail', args=[self.beto.id])).status_code, 404)

    def test_perfil_mostra_relacao_e_exige_login(self):
        make_friends(self.ana, self.beto)
        self.login(self.ana)
        data = self.client.get(reverse('friends:user-profile', args=[self.beto.id])).data
        self.assertEqual((data['relation'], data['can_message']), ('friend', True))
        self.assertNotIn('email', data)
        self.assertFalse(self.client.get(reverse('friends:user-profile', args=[self.cris.id])).data['can_message'])
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(reverse('friends:user-profile', args=[self.beto.id])).status_code, 403)
