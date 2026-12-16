from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from communities.models import Challenge, ChallengeEntry, ChallengeParticipation, Membership, Post
from core.testing import image_file, make_friends
from notifications.models import Notification

from .test_communities import CommunityBase


class ChallengePostTests(CommunityBase):
    def setUp(self):
        super().setUp()
        today = timezone.localdate()
        self.run_ch = Challenge.objects.create(
            community=self.community, name='30 km no mês', metric='distance_km', goal=30,
            starts_on=today - timedelta(days=1), ends_on=today + timedelta(days=10), created_by=self.leader)
        self.act_ch = Challenge.objects.create(
            community=self.community, name='Atividades', metric='activity_count', goal=5,
            starts_on=today - timedelta(days=1), ends_on=today + timedelta(days=10), created_by=self.leader)

    def post(self, user, **data):
        self.login(user)
        return self.client.post(self.url('posts', self.community.pk), data, format='multipart')

    def progress(self, user, ch=None):
        self.login(user)
        res = self.client.get(self.url('challenge', (ch or self.run_ch).pk))
        return res.data

    def test_publicacao_registra_participacao_com_vinculo_real(self):
        res = self.post(self.member, text='Corri hoje!', challenge=self.run_ch.pk, challenge_value='5,5')
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data['challenge']['hashtag'], '#30KmNoMes')
        self.assertEqual(Decimal(str(res.data['challenge']['value'])), Decimal('5.50'))
        post = Post.objects.get()
        self.assertEqual(post.challenge, self.run_ch)
        entry = ChallengeEntry.objects.get()
        self.assertEqual((entry.post, entry.user, entry.value), (post, self.member, Decimal('5.50')))
        self.assertTrue(ChallengeParticipation.objects.filter(challenge=self.run_ch, user=self.member).exists())
        data = self.progress(self.member)
        self.assertEqual(Decimal(str(data['my_progress'])), Decimal('5.50'))
        self.assertEqual(Decimal(str(data['collective_progress'])), Decimal('5.50'))

    def test_progresso_individual_e_coletivo(self):
        self.post(self.member, text='a', challenge=self.run_ch.pk, challenge_value='5')
        self.post(self.mod, text='b', challenge=self.run_ch.pk, challenge_value='7')
        data = self.progress(self.member)
        self.assertEqual(Decimal(str(data['my_progress'])), Decimal('5'))
        self.assertEqual(Decimal(str(data['collective_progress'])), Decimal('12'))
        self.assertEqual(len(data['participants']), 2)

    def test_pagina_do_desafio_lista_as_publicacoes(self):
        self.post(self.member, text='a', challenge=self.run_ch.pk, challenge_value='5')
        self.post(self.member, text='sem desafio')
        self.login(self.leader)
        res = self.client.get(self.url('challenge-posts', self.run_ch.pk))
        self.assertEqual([p['text'] for p in res.data['results']], ['a'])
        self.login(self.outsider)
        self.assertEqual(self.client.get(self.url('challenge-posts', self.run_ch.pk)).status_code, 403)

    def test_valor_validado_por_unidade(self):
        bad = lambda ch, v: self.post(self.member, text='x', challenge=ch.pk, challenge_value=v).status_code
        self.assertEqual(bad(self.run_ch, '0'), 400)
        self.assertEqual(bad(self.run_ch, '-3'), 400)
        self.assertEqual(bad(self.run_ch, 'abc'), 400)
        self.assertEqual(bad(self.run_ch, '501'), 400)
        self.assertEqual(bad(self.act_ch, '1,5'), 400)       # atividades = inteiro
        self.assertEqual(bad(self.act_ch, '25'), 400)
        self.assertEqual(self.post(self.member, text='x', challenge=self.run_ch.pk).status_code, 400)  # sem valor
        self.assertEqual(Post.objects.count(), 0)            # nada fica salvo pela metade
        self.assertEqual(ChallengeEntry.objects.count(), 0)
        self.assertEqual(self.post(self.member, text='x', challenge=self.act_ch.pk, challenge_value='2').status_code, 201)

    def test_evita_registro_duplicado_por_reenvio(self):
        self.assertEqual(self.post(self.member, text='a', challenge=self.run_ch.pk, challenge_value='5').status_code, 201)
        self.assertEqual(self.post(self.member, text='a', challenge=self.run_ch.pk, challenge_value='5').status_code, 409)
        self.assertEqual(self.post(self.member, text='b', challenge=self.run_ch.pk, challenge_value='6').status_code, 201)
        self.assertEqual(ChallengeEntry.objects.count(), 2)
        self.assertEqual(Post.objects.count(), 2)

    def test_desafio_de_outra_comunidade_encerrado_ou_futuro(self):
        from communities.models import Community
        other = Community.objects.create(name='Outra', created_by=self.leader)
        Membership.objects.create(community=other, user=self.leader, role='leader')
        alien = Challenge.objects.create(community=other, name='X', metric='hours', goal=5,
                                         starts_on=timezone.localdate(), ends_on=timezone.localdate(), created_by=self.leader)
        self.assertEqual(self.post(self.member, text='x', challenge=alien.pk, challenge_value='1').status_code, 400)
        today = timezone.localdate()
        old = Challenge.objects.create(community=self.community, name='Velho', metric='hours', goal=5,
                                       starts_on=today - timedelta(days=9), ends_on=today - timedelta(days=1), created_by=self.leader)
        self.assertEqual(self.post(self.member, text='x', challenge=old.pk, challenge_value='1').status_code, 400)
        fut = Challenge.objects.create(community=self.community, name='Futuro', metric='hours', goal=5,
                                       starts_on=today + timedelta(days=2), ends_on=today + timedelta(days=9), created_by=self.leader)
        self.assertEqual(self.post(self.member, text='x', challenge=fut.pk, challenge_value='1').status_code, 400)

    def test_nao_membro_nao_publica(self):
        self.assertEqual(self.post(self.outsider, text='x', challenge=self.run_ch.pk, challenge_value='1').status_code, 403)

    def test_foto_e_texto_junto_com_desafio(self):
        res = self.post(self.member, text='Foto!', image=image_file(), challenge=self.run_ch.pk, challenge_value='3')
        self.assertEqual(res.status_code, 201)
        self.assertTrue(res.data['image_url'])

    def test_excluir_publicacao_desfaz_o_progresso_mas_desafio_encerrado_mantem_post(self):
        pid = self.post(self.member, text='a', challenge=self.run_ch.pk, challenge_value='5').data['id']
        self.login(self.member)
        self.client.delete(self.url('post-delete', pid))
        self.assertEqual(ChallengeEntry.objects.count(), 0)
        self.assertEqual(Decimal(str(self.progress(self.member)['my_progress'])), Decimal('0'))
        # excluir o DESAFIO mantém a publicação no feed
        self.post(self.member, text='b', challenge=self.act_ch.pk, challenge_value='1')
        self.login(self.leader)
        self.client.delete(self.url('challenge', self.act_ch.pk))
        self.assertEqual(Post.objects.filter(text='b').count(), 1)
        self.assertIsNone(Post.objects.get(text='b').challenge)

    def test_registros_manuais_antigos_continuam_contando(self):
        ChallengeParticipation.objects.create(challenge=self.run_ch, user=self.member)
        ChallengeEntry.objects.create(challenge=self.run_ch, user=self.member, value=4, date=timezone.localdate())
        self.assertEqual(Decimal(str(self.progress(self.member)['my_progress'])), Decimal('4'))

    def test_publicacao_apos_encerramento_continua_visivel(self):
        self.post(self.member, text='a', challenge=self.run_ch.pk, challenge_value='5')
        self.run_ch.ends_on = timezone.localdate() - timedelta(days=1)
        self.run_ch.save()
        self.login(self.member)
        self.assertEqual(len(self.client.get(self.url('posts', self.community.pk)).data['results']), 1)
        self.assertEqual(len(self.client.get(self.url('challenge-posts', self.run_ch.pk)).data['results']), 1)


class TagTests(CommunityBase):
    def post(self, user, **data):
        self.login(user)
        return self.client.post(self.url('posts', self.community.pk), data, format='json')

    def test_marca_amigo_membro_e_notifica(self):
        make_friends(self.member, self.mod)
        res = self.post(self.member, text='Com o Moe', tagged=[self.mod.id])
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual([u['name'] for u in res.data['tagged']], ['Moe'])
        n = Notification.objects.get(user=self.mod, kind='post_tag')
        self.assertEqual(n.data['community_id'], self.community.pk)

    def test_nao_marca_quem_nao_e_amigo_nem_quem_nao_e_membro(self):
        make_friends(self.member, self.outsider)         # amigo, mas fora da comunidade
        self.assertEqual(self.post(self.member, text='x', tagged=[self.outsider.id]).status_code, 400)
        self.assertEqual(self.post(self.member, text='x', tagged=[self.mod.id]).status_code, 400)  # membro, mas não amigo
        self.assertEqual(Post.objects.count(), 0)
        self.assertFalse(Notification.objects.filter(kind='post_tag').exists())

    def test_amigos_marcaveis(self):
        make_friends(self.member, self.mod); make_friends(self.member, self.outsider)
        self.login(self.member)
        res = self.client.get(self.url('taggable-friends', self.community.pk))
        self.assertEqual([u['name'] for u in res.data], ['Moe'])
        self.login(self.outsider)
        self.assertEqual(self.client.get(self.url('taggable-friends', self.community.pk)).status_code, 403)

    def test_curtida_e_comentario_notificam_o_autor_sem_duplicar(self):
        pid = self.post(self.member, text='oi').data['id']
        self.login(self.mod)
        for _ in range(2):
            self.client.put(self.url('post-like', pid))
        self.client.delete(self.url('post-like', pid))
        self.client.put(self.url('post-like', pid))
        self.assertEqual(Notification.objects.filter(user=self.member, kind='post_like').count(), 1)
        self.client.post(self.url('comments', pid), {'text': 'legal'}, format='json')
        self.assertEqual(Notification.objects.filter(user=self.member, kind='post_comment').count(), 1)
        # autor curtindo o próprio post não gera aviso
        self.login(self.member)
        self.client.put(self.url('post-like', pid))
        self.assertEqual(Notification.objects.filter(user=self.member).count(), 2)
