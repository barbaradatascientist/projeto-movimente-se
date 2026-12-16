from django.urls import reverse

from communities.models import Community, Membership
from core.testing import BaseAPITest, image_file


class CommunityBase(BaseAPITest):
    def setUp(self):
        self.leader = self.make_user('Lia')
        self.mod = self.make_user('Moe')
        self.member = self.make_user('Mia')
        self.outsider = self.make_user('Otto')
        self.login(self.leader)
        res = self.client.post(reverse('communities:list-create'),
                               {'name': 'Trilheiros BH', 'description': 'Grupo de trilha'}, format='json')
        self.assertEqual(res.status_code, 201, res.data)
        self.community = Community.objects.get(pk=res.data['id'])
        for user, role in [(self.mod, 'moderator'), (self.member, 'member')]:
            Membership.objects.create(community=self.community, user=user, role=role)

    def url(self, name, *args):
        return reverse(f'communities:{name}', args=args)


class CommunityTests(CommunityBase):
    def test_criador_vira_lider_e_contagem(self):
        res = self.client.get(self.url('detail', self.community.pk))
        self.assertEqual(res.data['my_role'], 'leader')
        self.assertEqual(res.data['member_count'], 3)
        self.assertEqual(res.data['leader']['name'], 'Lia')

    def test_nome_duplicado_ignora_caixa(self):
        self.login(self.member)
        res = self.client.post(self.url('list-create'), {'name': 'trilheiros bh'}, format='json')
        self.assertEqual(res.status_code, 400)

    def test_cria_com_capa_e_valida_formato(self):
        self.login(self.member)
        ok = self.client.post(self.url('list-create'), {'name': 'Corrida', 'cover': image_file()}, format='multipart')
        self.assertEqual(ok.status_code, 201)
        self.assertTrue(ok.data['cover_url'].startswith('/media/communities/'))
        bad = self.client.post(self.url('list-create'),
                               {'name': 'Outra', 'cover': image_file('x.gif', 'GIF')}, format='multipart')
        self.assertEqual(bad.status_code, 400)

    def test_pesquisa_e_minhas(self):
        self.login(self.outsider)
        self.assertEqual(self.client.get(self.url('list-create') + '?search=trilha').data['count'], 1)
        self.assertEqual(self.client.get(self.url('list-create') + '?mine=true').data['count'], 0)
        self.client.post(self.url('join', self.community.pk))
        self.assertEqual(self.client.get(self.url('list-create') + '?mine=true').data['count'], 1)

    def test_entrar_duas_vezes_da_409(self):
        self.login(self.outsider)
        self.assertEqual(self.client.post(self.url('join', self.community.pk)).status_code, 201)
        self.assertEqual(self.client.post(self.url('join', self.community.pk)).status_code, 409)
        self.assertEqual(Membership.objects.filter(user=self.outsider).count(), 1)

    def test_so_lider_edita_e_exclui(self):
        for user in (self.mod, self.member, self.outsider):
            self.login(user)
            url = self.url('detail', self.community.pk)
            self.assertEqual(self.client.patch(url, {'name': 'x'}, format='json').status_code, 403)
            self.assertEqual(self.client.delete(url).status_code, 403)
        self.login(self.leader)
        self.assertEqual(self.client.patch(url, {'name': 'Novo'}, format='json').status_code, 200)
        self.assertEqual(self.client.delete(url).status_code, 204)

    def test_membros_so_para_membros(self):
        self.login(self.outsider)
        self.assertEqual(self.client.get(self.url('members', self.community.pk)).status_code, 403)
        self.login(self.member)
        self.assertEqual(len(self.client.get(self.url('members', self.community.pk)).data), 3)

    def test_lider_promove_e_remove_moderador(self):
        self.login(self.leader)
        url = self.url('member', self.community.pk, self.member.pk)
        self.assertEqual(self.client.patch(url, {'role': 'moderator'}, format='json').data['role'], 'moderator')
        self.assertEqual(self.client.patch(url, {'role': 'member'}, format='json').data['role'], 'member')
        self.assertEqual(self.client.patch(url, {'role': 'leader'}, format='json').status_code, 400)

    def test_moderador_e_membro_nao_gerenciam_membros(self):
        for user in (self.mod, self.member):
            self.login(user)
            url = self.url('member', self.community.pk, self.outsider.pk)
            self.assertEqual(self.client.patch(url, {'role': 'moderator'}, format='json').status_code, 403)
            alvo = self.url('member', self.community.pk, self.member.pk)
            self.assertEqual(self.client.delete(alvo).status_code, 403)

    def test_lider_remove_membro_mas_nao_a_si_mesmo(self):
        self.login(self.leader)
        self.assertEqual(self.client.delete(self.url('member', self.community.pk, self.member.pk)).status_code, 204)
        self.assertEqual(self.client.delete(self.url('member', self.community.pk, self.leader.pk)).status_code, 400)

    def test_sair_da_comunidade(self):
        self.login(self.member)
        self.assertEqual(self.client.delete(self.url('leave', self.community.pk)).status_code, 204)
        self.assertEqual(self.client.delete(self.url('leave', self.community.pk)).status_code, 403)
        self.login(self.leader)
        self.assertEqual(self.client.delete(self.url('leave', self.community.pk)).status_code, 400)

    def test_exige_login(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.url('list-create')).status_code, 403)

    def test_comunidade_inexistente_404(self):
        self.assertEqual(self.client.get(self.url('detail', 9999)).status_code, 404)
