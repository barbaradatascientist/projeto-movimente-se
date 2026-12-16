from django.core.files.uploadedfile import SimpleUploadedFile

from communities.models import Post
from core.testing import image_file

from .test_communities import CommunityBase


class FeedTests(CommunityBase):
    def publish(self, user, **data):
        self.login(user)
        return self.client.post(self.url('posts', self.community.pk), data, format='multipart')

    def test_todos_os_papeis_publicam_texto_e_foto(self):
        for user in (self.leader, self.mod, self.member):
            res = self.publish(user, text=f'Oi de {user.first_name}', image=image_file())
            self.assertEqual(res.status_code, 201, res.data)
            self.assertTrue(res.data['image_url'].startswith('/media/posts/'))
        feed = self.client.get(self.url('posts', self.community.pk)).data
        self.assertEqual(feed['count'], 3)
        self.assertEqual(feed['results'][0]['author_role'], 'member')  # mais recente primeiro

    def test_nao_membro_nao_le_nem_publica(self):
        self.login(self.outsider)
        self.assertEqual(self.client.get(self.url('posts', self.community.pk)).status_code, 403)
        self.assertEqual(self.publish(self.outsider, text='oi').status_code, 403)

    def test_post_vazio_e_arquivo_invalido(self):
        self.assertEqual(self.publish(self.member, text='  ').status_code, 400)
        fake = SimpleUploadedFile('a.png', b'lixo', content_type='image/png')
        self.assertEqual(self.publish(self.member, text='x', image=fake).status_code, 400)

    def test_curtir_e_descurtir_sem_duplicar(self):
        post = self.publish(self.member, text='oi').data
        url = self.url('post-like', post['id'])
        self.login(self.mod)
        self.assertEqual(self.client.put(url).data, {'liked': True, 'like_count': 1})
        self.assertEqual(self.client.put(url).data, {'liked': True, 'like_count': 1})
        self.login(self.leader)
        self.assertEqual(self.client.put(url).data['like_count'], 2)
        self.assertEqual(self.client.delete(url).data, {'liked': False, 'like_count': 1})
        feed = self.client.get(self.url('posts', self.community.pk)).data['results'][0]
        self.assertEqual((feed['like_count'], feed['liked_by_me']), (1, False))

    def test_nao_membro_nao_curte(self):
        post = self.publish(self.member, text='oi').data
        self.login(self.outsider)
        self.assertEqual(self.client.put(self.url('post-like', post['id'])).status_code, 403)

    def test_comentarios_apenas_texto(self):
        post = self.publish(self.member, text='oi').data
        url = self.url('comments', post['id'])
        self.login(self.mod)
        ok = self.client.post(url, {'text': 'Legal!'}, format='json')
        self.assertEqual(ok.status_code, 201)
        # Arquivos são recusados: o endpoint só aceita JSON.
        res = self.client.post(url, {'text': 'x', 'image': image_file()}, format='multipart')
        self.assertEqual(res.status_code, 415)
        self.assertEqual(self.client.post(url, {'text': '  '}, format='json').status_code, 400)
        self.assertEqual(len(self.client.get(url).data), 1)
        feed = self.client.get(self.url('posts', self.community.pk)).data['results'][0]
        self.assertEqual(feed['comment_count'], 1)

    def test_nao_membro_nao_comenta(self):
        post = self.publish(self.member, text='oi').data
        self.login(self.outsider)
        res = self.client.post(self.url('comments', post['id']), {'text': 'oi'}, format='json')
        self.assertEqual(res.status_code, 403)
        self.assertEqual(self.client.get(self.url('comments', post['id'])).status_code, 403)

    def test_exclusao_de_post_autor_ou_lider(self):
        post = self.publish(self.member, text='oi').data
        url = self.url('post-delete', post['id'])
        for user in (self.mod, self.outsider):
            self.login(user)
            self.assertEqual(self.client.delete(url).status_code, 403)
        self.login(self.leader)
        self.assertEqual(self.client.delete(url).status_code, 204)
        own = self.publish(self.member, text='meu').data
        self.assertEqual(self.client.delete(self.url('post-delete', own['id'])).status_code, 204)
        self.assertEqual(Post.objects.count(), 0)

    def test_exclusao_de_comentario_autor_ou_lider(self):
        post = self.publish(self.member, text='oi').data
        self.login(self.mod)
        c = self.client.post(self.url('comments', post['id']), {'text': 'a'}, format='json').data
        self.login(self.member)
        self.assertEqual(self.client.delete(self.url('comment-delete', c['id'])).status_code, 403)
        self.login(self.mod)
        self.assertEqual(self.client.delete(self.url('comment-delete', c['id'])).status_code, 204)
