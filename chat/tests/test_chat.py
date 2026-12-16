from django.urls import reverse

from chat.models import Conversation, Message
from communities.models import Community, Membership
from core.testing import BaseAPITest


class ChatTests(BaseAPITest):
    def setUp(self):
        self.ana = self.make_user('Ana')
        self.beto = self.make_user('Beto')
        self.cris = self.make_user('Cris')   # divide comunidade com a Ana
        community = Community.objects.create(name='Grupo', created_by=self.ana)
        Membership.objects.create(community=community, user=self.ana, role='leader')
        Membership.objects.create(community=community, user=self.cris)
        self.conv_url = reverse('chat:conversations')

    def open(self, user, other):
        self.login(user)
        return self.client.post(self.conv_url, {'user_id': other.id}, format='json')

    def test_abre_conversa_e_reaproveita_a_existente(self):
        first = self.open(self.ana, self.cris)
        self.assertEqual(first.status_code, 201)
        again = self.open(self.ana, self.cris)
        self.assertEqual(again.status_code, 200)
        other_side = self.open(self.cris, self.ana)   # iniciada pelo outro lado
        self.assertEqual(other_side.status_code, 200)
        self.assertEqual({first.data['id'], again.data['id'], other_side.data['id']}, {first.data['id']})
        self.assertEqual(Conversation.objects.count(), 1)
        self.assertEqual(first.data['other_user']['name'], 'Cris')

    def test_nao_inicia_com_quem_nao_divide_comunidade(self):
        self.assertEqual(self.open(self.ana, self.beto).status_code, 403)
        self.assertEqual(Conversation.objects.count(), 0)

    def test_nao_conversa_consigo_nem_com_inexistente(self):
        self.assertEqual(self.open(self.ana, self.ana).status_code, 400)
        self.login(self.ana)
        self.assertEqual(self.client.post(self.conv_url, {'user_id': 9999}, format='json').status_code, 404)
        self.assertEqual(self.client.post(self.conv_url, {}, format='json').status_code, 400)

    def test_envia_recebe_e_historico(self):
        cid = self.open(self.ana, self.cris).data['id']
        url = reverse('chat:messages', args=[cid])
        self.assertEqual(self.client.post(url, {'text': 'Oi Cris'}, format='json').status_code, 201)
        self.assertEqual(self.client.post(url, {'text': '   '}, format='json').status_code, 400)
        self.login(self.cris)
        msgs = self.client.get(url).data
        self.assertEqual([m['text'] for m in msgs], ['Oi Cris'])
        self.assertEqual((msgs[0]['sender']['name'], msgs[0]['mine']), ('Ana', False))
        self.client.post(url, {'text': 'Oi Ana'}, format='json')
        self.login(self.ana)
        news = self.client.get(url + f'?after={msgs[0]["id"]}').data
        self.assertEqual([m['text'] for m in news], ['Oi Ana'])
        conv = self.client.get(self.conv_url).data
        self.assertEqual(conv[0]['last_message']['text'], 'Oi Ana')

    def test_terceiros_nao_acessam_a_conversa(self):
        cid = self.open(self.ana, self.cris).data['id']
        Message.objects.create(conversation_id=cid, sender=self.ana, text='segredo')
        url = reverse('chat:messages', args=[cid])
        self.login(self.beto)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {'text': 'oi'}, format='json').status_code, 404)
        self.assertEqual(self.client.get(self.conv_url).data, [])

    def test_exige_login(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.conv_url).status_code, 403)
