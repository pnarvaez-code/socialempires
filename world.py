from sessions import session, neighbor_session, public_neighbors, registered_neighbors, local_picture
def exploration_ranking(user_id):
    own = session(user_id) or neighbor_session(user_id)
    tid = int(own['playerInfo'].get('default_map', 0))
    def e(sv, pos, mid=0):
        i, t = sv['playerInfo'], sv['maps'][mid]
        return {'posicion': pos, 'nivel': 1, 'user_id': str(i['pid']), 'name': i.get('name') or i['map_names'][mid], 'level': int(t.get('level', 1)), 'race': t.get('race', 'h'), 'map': str(mid), 'pic': local_picture(i.get('pic'))}
    pls = registered_neighbors(user_id)
    opps = pls + public_neighbors()[:max(0, 7 - len(pls))]
    return {'world_id': 0, 'continent': [e(own, 0, tid)] + [e(o, k + 1, int(o['playerInfo'].get('default_map', 0))) for k, o in enumerate(opps)]}
