from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from core.testing import BaseAPITest, image_file


class AvatarTests(BaseAPITest):
    def setUp(self):
        self.ana = self.make_user('Ana')
        self.url = reverse('users:avatar')

    def test_envia_e_substitui_foto(self):
        self.login(self.ana)
        res = self.client.post(self.url, {'avatar': image_file()}, format='multipart')
        self.assertEqual(res.status_code, 200)
        first = res.data['avatar_url']
        self.assertTrue(first.startswith('/media/avatars/'))
        res = self.client.post(self.url, {'avatar': image_file('outra.png')}, format='multipart')
        self.assertNotEqual(res.data['avatar_url'], first)
        self.assertEqual(self.client.get(reverse('users:me')).data['avatar_url'], res.data['avatar_url'])

    def test_remove_foto(self):
        self.login(self.ana)
        self.client.post(self.url, {'avatar': image_file()}, format='multipart')
        self.assertEqual(self.client.delete(self.url).status_code, 204)
        self.assertIsNone(self.client.get(reverse('users:me')).data['avatar_url'])

    def test_rejeita_formato_e_arquivo_invalidos(self):
        self.login(self.ana)
        gif = self.client.post(self.url, {'avatar': image_file('a.gif', 'GIF')}, format='multipart')
        self.assertEqual(gif.status_code, 400)
        fake = SimpleUploadedFile('a.png', b'nao sou imagem', content_type='image/png')
        self.assertEqual(self.client.post(self.url, {'avatar': fake}, format='multipart').status_code, 400)

    def test_rejeita_arquivo_grande(self):
        self.login(self.ana)
        big = SimpleUploadedFile('a.png', image_file().read() + b'0' * (2 * 1024 * 1024), content_type='image/png')
        self.assertEqual(self.client.post(self.url, {'avatar': big}, format='multipart').status_code, 400)

    def test_exige_login(self):
        self.assertEqual(self.client.post(self.url, {}, format='multipart').status_code, 403)
