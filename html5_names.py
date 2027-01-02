"""Nombres en español para el catálogo del cliente HTML5.

La configuración original solo trae los nombres en inglés. Se traducen los
elementos habituales; lo que no esté aquí conserva su nombre original.
"""
import re

from get_game_config import get_item_from_id

NAMES = {
    'Necro Gollum': 'Gólem necro', 'Necro Executioner': 'Verdugo necro', 'Necro Gryphon': 'Grifo necro', 'Necro Abomination': 'Abominación necro', 'Archer Orc': 'Orco arquero',
    'House': 'Casa', 'Mill': 'Molino', 'Pumpkin Crop': 'Campo de calabazas', 'Eggplant Field': 'Campo de berenjenas',
    'Farm Land': 'Granja', 'Sheep Ranch': 'Rancho de ovejas', 'Cow Ranch': 'Rancho de vacas', 'Gold Mine': 'Mina de oro',
    'Stone Mine': 'Mina de piedra', 'Tree': 'Árbol', 'Blacksmith': 'Herrería', 'Market': 'Mercado', 'Church': 'Iglesia',
    'University': 'Universidad', 'Town Hall': 'Ayuntamiento', 'Castle': 'Castillo', 'Tower': 'Torre', 'Wall': 'Muralla',
    'Wall Door': 'Puerta de muralla', 'Barracks': 'Cuartel', 'Archery': 'Arquería', 'Stables': 'Establo',
    'Archery Stables': 'Establo de arqueros', 'Workshop': 'Taller de asedio', 'Yellow Flowers': 'Flores amarillas',
    'White Flowers': 'Flores blancas', 'Purple Flowers': 'Flores lilas', 'Red Flowers': 'Flores rojas',
    'Pink Flowers': 'Flores rosas', 'Green Flowers': 'Flores verdes', 'Maya Fire': 'Fuego maya', 'Stone': 'Piedra',
    'Gold': 'Oro', 'Regenerating gold ...': 'Oro regenerándose', 'Regenerating stone ...': 'Piedra regenerándose',
    'Lumber Mill': 'Aserradero', 'Yellow Tree': 'Árbol amarillo', 'Blue Tree': 'Árbol azul', 'Chinese Tree': 'Árbol chino',
    'Purple Tree': 'Árbol lila', 'Orange Tree': 'Árbol naranja', 'Red Tree': 'Árbol rojo', 'Horror Tree': 'Árbol del terror',
    'Green Tree': 'Árbol verde', 'Blue Flag': 'Bandera azul', 'Orange Flag': 'Bandera naranja', 'Red Flag': 'Bandera roja',
    'Eagle Flag': 'Bandera del águila', 'Green Flag': 'Bandera verde', 'Skulls': 'Calaveras', 'Roman Column': 'Columna romana',
    'Skeleton Statue': 'Estatua de esqueleto', 'Minotaur Statue': 'Estatua de minotauro', 'Dragon Statue': 'Estatua de dragón',
    'Mongol Statue': 'Estatua mongola', 'King Statue': 'Estatua del rey', 'Soldier Statue': 'Estatua de soldado',
    'Viking Statue': 'Estatua vikinga', 'Fountain': 'Fuente', 'Ancient Ceramic': 'Cerámica antigua', 'Golden Totem': 'Tótem dorado',
    'Troll House': 'Casa troll', 'Troll Farm': 'Granja troll', 'Troll Mill': 'Molino troll', 'Troll Lumber Mill': 'Aserradero troll',
    'Troll Gold Mine': 'Mina de oro troll', 'Troll Stone Mine': 'Mina de piedra troll', 'Troll Tower': 'Torre troll', 'Troll Wall': 'Muralla troll',
    'Troll Castle': 'Castillo troll', 'Troll Hall': 'Ayuntamiento troll', 'Troll Market': 'Mercado troll', 'Troll Harbour': 'Puerto troll',
    'Troll Zeppelin': 'Zepelín troll', 'Troll Eagles': 'Águilas troll', 'Troll Statue': 'Estatua troll', 'Troll Bathroom': 'Baño troll',
    'Boar Stable': 'Establo de jabalíes', 'Boar Ranch': 'Rancho de jabalíes', 'Voodoo Lounge': 'Salón vudú',
    # Lo que solo se ve en las islas.
    'Power Gem': 'Gema de poder', 'Golem Altar': 'Altar del gólem', 'Kidnapped Units': 'Unidades secuestradas', 'Key': 'Llave',
    'Locked Gate': 'Puerta cerrada', 'Water Well': 'Pozo', 'Brazier': 'Brasero', 'Rockdriller Skull': 'Calavera de perforarrocas',
    'Captured Siege': 'Máquinas capturadas', 'Viper Nest': 'Nido de víboras', 'Demonic Sculpture': 'Escultura demoníaca', 'Mask': 'Máscara',
    'Pile of skulls': 'Montón de calaveras', 'Column': 'Columna', 'Deep Hole': 'Foso', 'Rock Statue': 'Estatua de piedra',
    'Portal to Hell': 'Portal al infierno', 'Orb of Power': 'Orbe de poder', 'Relic': 'Reliquia', 'Chained Atlas Titan': 'Titán Atlas encadenado',
    'Palmera2': 'Palmeras', 'Palmera4': 'Palmeras', 'Palmera8': 'Palmeras', 'ArbolNevado2': 'Árboles nevados', 'ArbolNevado4': 'Árboles nevados',
    'ArbolNevado8': 'Árboles nevados', 'Lago2': 'Lago', 'Lago4': 'Lago', 'Monticulo': 'Montículo', 'PlacasHielo': 'Placas de hielo',
    'RocaCalavera': 'Roca calavera', 'RocaMinerales2': 'Roca con minerales', 'RocaMinerales3': 'Roca con minerales',
    'RocaMinerales3b': 'Roca con minerales', 'RocaMinerales4': 'Roca con minerales',
    'Troll Hut': 'Cabaña troll', 'Troll Cave': 'Cueva troll', 'Treasure Chest': 'Cofre del tesoro',
    'Altar of Heroes': 'Altar de los héroes', "Wizard's Castle": 'Castillo del mago', 'Eagles': 'Águilas',
    'Healing Spring': 'Manantial curativo', 'Carrot Field': 'Campo de zanahorias', 'Watermelon Field': 'Campo de sandías',
    'Cathedral': 'Catedral', 'Mechanics': 'Academia de mecánica', 'Kamikaze Center': 'Centro kamikaze',
    'Fire Workshop': 'Taller de fuego', 'Treasure Mine': 'Mina del tesoro', 'Vineyard': 'Viñedo', 'Academy': 'Academia',
    'Minery Academy': 'Academia minera', 'Forestry Academy': 'Academia forestal', 'Harbor': 'Puerto',
    'Sacrifice Altar': 'Altar de sacrificios', 'Nursery': 'Guardería de animales', 'Training Stables': 'Establo de doma',
    'Noble Mansion': 'Mansión noble', 'Temple': 'Templo', 'Baths': 'Baños', 'Tavern': 'Taberna', 'Restaurant': 'Restaurante',
    'Bakery': 'Panadería', 'Allies Building': 'Casa de aliados', 'Heroes Grave': 'Tumba de héroes', 'Allies Market': 'Mercado de aliados',
    'Zeppelin Tower': 'Torre del zepelín', 'Odin Statue': 'Estatua de Odín', 'Oil Tower': 'Torre de aceite',
    'Elephant Stables': 'Establo de elefantes', 'Tower Workshop': 'Taller de torres', 'Recruitment Prize': 'Premio de reclutamiento',
    'Weather Machine': 'Máquina del clima', 'Time Machine': 'Máquina del tiempo',
    'Round Table': 'Mesa redonda', 'Mummy Pyramid': 'Pirámide de momias', 'Wizardry Academy': 'Academia de magia',
    'Water Tower': 'Torre de agua', "Neptune's Palace": 'Palacio de Neptuno', 'Elf House': 'Casa élfica', 'Fortress': 'Fortaleza',
    'Great Church': 'Gran iglesia', 'Ent Barrack': 'Cuartel de ents', 'Infernal Wall': 'Muralla infernal',
    'Infernal Quarters': 'Cuartel infernal', 'Infernal Headquarters': 'Cuartel general infernal', 'Graveyard': 'Cementerio',
    'Octopus': 'Pulpo', 'Skeleton': 'Esqueleto', 'Axe Skeleton': 'Esqueleto con hacha', 'Celestial Barracks': 'Cuartel celestial',
    'Celestial Field': 'Campo celestial', 'Mecha Barrack': 'Cuartel mecha', 'Legendary Castle': 'Castillo legendario',
    'Magnificent Castle': 'Castillo magnífico', 'Supreme Barracks': 'Cuartel supremo', 'Dragon Breeding Nest': 'Nido de dragones',
    'Diamond Castle': 'Castillo de diamante', 'Zombie Barracks': 'Cuartel zombi', 'Monsters Nest': 'Nido de monstruos',
    'Icarus Barracks': 'Cuartel de Ícaro', 'Lythos Barracks': 'Cuartel Lythos', 'Survival arena': 'Arena de supervivencia',
    'Unit Warehouse': 'Almacén de unidades', 'Hades Barrack': 'Cuartel de Hades', 'Stratos Barracks': 'Cuartel Stratos',
    'Advanced Catapult Workshop': 'Taller de catapultas avanzadas', 'Cash Wonder': 'Maravilla del cash',
    'Necro Priest Castle': 'Castillo del nigromante', 'Dark Lord Barracks': 'Cuartel del señor oscuro',
    'Rider Academy': 'Academia de jinetes', 'Dragon Riding': 'Doma de dragones', 'Protection Dome': 'Cúpula protectora',
    'Tower Enhancer': 'Potenciador de torres', 'Sky Tower': 'Torre celeste', 'Pharaohs Gold Mine': 'Mina del faraón',
    'Pharaohs Tower': 'Torre del faraón', 'Pharaohs House': 'Casa del faraón', 'Sarcophagus': 'Sarcófago',
    'Emerald Sculpture': 'Escultura de esmeralda', 'Imperial Elf Tower': 'Torre élfica imperial',
    'Imperial Elf House': 'Casa élfica imperial', 'Dark Orc Wall': 'Muralla orca oscura', 'Dragons Statue': 'Estatua de dragones',
    'Vulcano': 'Volcán', 'Gladiator Mill': 'Molino gladiador', 'Gladiator Wall': 'Muralla gladiadora', 'Soul Mixer': 'Mezclador de almas',
    # Unidades
    'Villager': 'Aldeano', 'Priest': 'Sacerdote', 'Spearman': 'Lancero', 'Swordsman': 'Espadachín', 'Swordman': 'Espadachín',
    'Light Knight': 'Caballero ligero', 'Heavy Knight': 'Caballero pesado', 'Knight': 'Caballero', 'Powerful Knight': 'Caballero poderoso',
    'Light Archer': 'Arquero ligero', 'Heavy Archer': 'Arquero pesado', 'Archer': 'Arquero', 'Archer Knight': 'Arquero a caballo',
    'Small Troll': 'Troll pequeño', 'Devious Troll': 'Troll astuto', 'Big Troll': 'Troll grande', 'Battle Troll': 'Troll de batalla',
    'War Troll': 'Troll de guerra', 'Axethrower': 'Lanzahachas', 'Boar Rider': 'Jinete de jabalí', 'Ravager Troll': 'Troll devastador',
    'Wizard': 'Mago', 'Catapult': 'Catapulta', 'Ram': 'Ariete', 'Stone Golem': 'Gólem de piedra', 'Mummy': 'Momia',
    'War Elephant': 'Elefante de guerra', 'Berserker': 'Berserker', 'Paladin': 'Paladín', 'Pikeman': 'Piquero',
    'Sheep': 'Oveja', 'Cow': 'Vaca', 'Dragon': 'Dragón', 'Princess': 'Princesa', 'Wolf': 'Lobo',
    'Healer': 'Curandera', 'Settler': 'Colono', 'Elite Swordsman': 'Espadachín de élite', 'Elite Knight': 'Caballero de élite',
    'Long Swordsman': 'Espadachín de espada larga', 'Medium Knight': 'Caballero medio', 'Medium Archer': 'Arquero medio',
    'Medium Archer Knight': 'Arquero a caballo', 'Light Archer Knight': 'Arquero a caballo ligero', 'Heavy Archer Knight': 'Arquero a caballo pesado',
    'Powerful Archer Knight': 'Arquero a caballo poderoso', 'Scorpion': 'Escorpión', 'Cannon': 'Cañón', 'Elephant': 'Elefante',
    'Rehabbed Troll': 'Troll rehabilitado', 'Warrior Princess': 'Princesa guerrera', 'Prince Arthur': 'Príncipe Arturo',
    'Ranger': 'Explorador', 'Nice Troll': 'Troll amable', 'Powerful Swordsman': 'Espadachín poderoso', 'Powerful Archer': 'Arquero poderoso',
    'Ship': 'Barco', 'Eagle': 'Águila', 'Giant Yeti': 'Yeti gigante', 'Penguin': 'Pingüino', 'Valkyrie': 'Valquiria', 'High Elf': 'Alto elfo',
    'Elite Master Knight': 'Gran maestre', 'Fire Cannon': 'Cañón de fuego', 'Monk': 'Monje', 'Engineer': 'Ingeniero', 'Horse': 'Caballo',
    'Alliance Knight': 'Caballero de la alianza', 'Chinese Archer': 'Arquero chino', 'Aztec Warrior': 'Guerrero azteca',
    'Elephant Rider': 'Jinete de elefante', 'Mobile Tower': 'Torre móvil', 'Royal Swordsman': 'Espadachín real', 'Royal Archer': 'Arquero real',
    'Royal Knight': 'Caballero real', 'Neptune': 'Neptuno', 'Infernal Demon': 'Demonio infernal', 'Demon Crusher': 'Demonio triturador',
    'Celestial Soldier': 'Soldado celestial', 'Celestial Mech': 'Mecha celestial', 'Celestial Supreme': 'Celestial supremo',
    'Scary Zombie': 'Zombi aterrador', 'Icarus': 'Ícaro', 'Lythos Titan': 'Titán Lythos', 'Stratos Titan': 'Titán Stratos',
    'Advanced Catapult': 'Catapulta avanzada', 'Necro Priest': 'Nigromante', 'Necro Dark Lord': 'Señor oscuro', 'Necro Fork Soldier': 'Soldado necro',
    'Scarab Rider': 'Jinete de escarabajo', 'Imperial Elf Sword': 'Espadachín élfico', 'Imperial Elf Archer': 'Arquero élfico', 'Elf Priest': 'Sacerdote elfo',
    'Imperial Elf Gryphon': 'Grifo élfico', 'Red Bull Rider': 'Jinete de toro rojo', 'Elven Eagle Rider': 'Jinete de águila élfico',
    'Crusher Orc': 'Orco triturador', 'Golden Paladin': 'Paladín dorado', 'Big Basher Orc': 'Gran orco', 'Black Lizard Rider': 'Jinete de lagarto negro',
    'Wyvern Rider': 'Jinete de guiverno', 'Spearman Gladiator': 'Gladiador lancero', 'Lizard Gladiator': 'Gladiador lagarto', 'Mace Gladiator': 'Gladiador de maza',
    'Bull Gladiator': 'Gladiador toro', 'Burning Tiger': 'Tigre ardiente', 'Caesar Gladiator': 'César gladiador', 'Punisher Knight': 'Caballero castigador',
}
COUNTRIES = {
    'Belgium': 'Bélgica', 'Canada': 'Canadá', 'Catalonia': 'Cataluña', 'Switzerland': 'Suiza', 'Germany': 'Alemania',
    'Spain': 'España', 'France': 'Francia', 'UK': 'Reino Unido', 'Italy': 'Italia', 'Mexico': 'México',
    'Netherlands': 'Países Bajos', 'Philippines': 'Filipinas', 'Sweden': 'Suecia', 'Turkey': 'Turquía', 'USA': 'Estados Unidos',
}


DRAGONS = {
    'Bahamut Dragon': 'Bahamut', 'Waterborn Bahamut Dragon': 'Bahamut nacido del agua',
    'Furious Dragon': 'Dragón furioso', 'Stormy Dragon': 'Dragón de tormenta', 'Sayan Dragon': 'Dragón sayan', 'Golden Dragon': 'Dragón dorado',
    'Two-Headed Dragon': 'Dragón de dos cabezas', 'Black Dragon': 'Dragón negro', 'Epic 2-Head Dragon': 'Dragón épico bicéfalo',
    'Infernal Dragon': 'Dragón infernal', 'Heavy Dragon': 'Dragón pesado', 'Crystal Dragon': 'Dragón de cristal', 'Furious Bull Dragon': 'Dragón toro furioso',
    'Angelical Dragon': 'Dragón angelical', 'Rubies Dragon': 'Dragón de rubíes', 'Death Dragon': 'Dragón de la muerte', 'Vulcano Dragon': 'Dragón volcánico',
    'Green Bahamut Dragon': 'Bahamut verde', 'Red Bahamut Dragon': 'Bahamut rojo', 'Electric Bahamut Dragon': 'Bahamut eléctrico',
    'Golden Bahamut Dragon': 'Bahamut dorado', 'Pharaoh Bahamut Dragon': 'Bahamut faraón', 'Black Bahamut Dragon': 'Bahamut negro',
    'Paladin Bahamut Dragon': 'Bahamut paladín', 'Supreme Bahamut Dragon': 'Bahamut supremo', 'Sky Bahamut Dragon': 'Bahamut celeste',
    'Fireborn Bahamut Dragon': 'Bahamut nacido del fuego', 'Dynasty Dragon': 'Dragón de la dinastía', 'Electric Dynasty Dragon': 'Dragón eléctrico de la dinastía',
    'Golden Dynasty Dragon': 'Dragón dorado de la dinastía', '2-Head Frostfire Dragon': 'Dragón bicéfalo de hielo y fuego', 'Rainbow Dragon': 'Dragón arcoíris',
    'Solar Dragon': 'Dragón solar', '2-Head Holydeath Dragon': 'Dragón bicéfalo sagrado', 'Galaxy Dragon': 'Dragón galáctico', '3-Head Dragon': 'Dragón de tres cabezas',
    'Star Dragon': 'Dragón estelar', 'Hell Abyss Dragon': 'Dragón del abismo', '3-Head Primal Dragon': 'Dragón primigenio de tres cabezas',
    'Green Extreme Dragon': 'Dragón extremo verde', 'Electric Extreme Dragon': 'Dragón extremo eléctrico', 'Golden Extreme Dragon': 'Dragón extremo dorado',
    'Fire Extreme Dragon': 'Dragón extremo de fuego', 'Bull Extreme Dragon': 'Dragón toro extremo', 'Diamonds Savage Dragon': 'Dragón salvaje de diamante',
    'Space Savage Dragon': 'Dragón salvaje del espacio', 'Forge Dragon': 'Dragón de la forja', 'Demon Dragon': 'Dragón demonio', 'Spawn Savage Dragon': 'Dragón salvaje engendro',
    'Black Demon Epic Dragon': 'Dragón demonio negro épico', 'Ent Ancient Dragon': 'Dragón ent ancestral', 'Ghost Epic Dragon': 'Dragón fantasma épico',
    'Red Armor Dragon': 'Dragón de armadura roja', 'Dark Horror Ancient Dragon': 'Dragón ancestral del horror',
}
NAMES.update(DRAGONS)
NAMES.update({
    'Small Refuge': 'Refugio pequeño', 'Large Refuge': 'Refugio grande', 'Pyramid': 'Pirámide', 'Garden': 'Jardín', 'Golden Fountain': 'Fuente dorada',
    'Frozen Mammoth': 'Mamut congelado', 'Crocodile Pit': 'Foso de cocodrilos', 'Life Tree': 'Árbol de la vida', 'Guillotine': 'Guillotina', 'Prison': 'Prisión',
    'Fly': 'Mosca', 'Summoned Golem': 'Gólem invocado', 'Summoned Yeti': 'Yeti invocado', 'Draggy': 'Dragoncito', 'Lightning Draggy': 'Dragoncito eléctrico',
    'Green Draggy': 'Dragoncito verde', 'Giant Viper': 'Víbora gigante', 'Tiger Spider': 'Araña tigre', 'Dragon Rider I': 'Jinete de dragón I',
    'Dragon Rider II': 'Jinete de dragón II', 'Dragon Rider III': 'Jinete de dragón III', 'Supreme Dragon Temple': 'Templo del dragón supremo',
    'Bahamut Heart': 'Corazón de Bahamut',
})

# Personajes, civilizaciones y maravillas.
NAMES |= {
    '2-Head Orc': 'Orco bicéfalo', '4-Weapons Gladiator': 'Gladiador de cuatro armas', 'Abu Simbel Statue': 'Estatua de Abu Simbel',
    'Albino Werewolf': 'Hombre lobo albino', 'Alexandria Library': 'Biblioteca de Alejandría', 'Ally Cart': 'Carro aliado',
    'Amazon Warrior': 'Guerrera amazona', 'Ancient Ruins': 'Ruinas antiguas', 'Antimatter Golem': 'Gólem de antimateria',
    'Antimatter Wizard': 'Mago de antimateria', 'Anubis Avatar': 'Avatar de Anubis', 'Anubis God': 'Dios Anubis',
    'Anubis Statue': 'Estatua de Anubis', 'Anubis Temple': 'Templo de Anubis', 'Atlantis Archer': 'Arquero de la Atlántida',
    'Atlantis Decoration': 'Adorno de la Atlántida', 'Atlantis Warrior': 'Guerrero de la Atlántida', 'Atlas Titan': 'Titán Atlas',
    'Atomic Godzilla': 'Godzilla atómico', 'Atrocity': 'Atrocidad', 'Attack Booster Wizard': 'Mago potenciador',
    'Avenging Paladin': 'Paladín vengador', 'Axe Viking': 'Vikingo con hacha', 'Aztec Ball Field': 'Juego de pelota azteca',
    'Aztec Boss': 'Jefe azteca', 'Aztec Calendar': 'Calendario azteca', 'Aztec Decoration': 'Adorno azteca',
    'Babylon Gardens': 'Jardines de Babilonia', 'Bamboo Mill': 'Molino de bambú', 'Barbarian': 'Bárbaro', 'Beholder Eye': 'Ojo vigilante',
    'Black Anubis': 'Anubis negro', 'Black Castle': 'Castillo negro', 'Black Elephant': 'Elefante negro', 'Black Ninja': 'Ninja negro',
    'Black Witch': 'Bruja negra', 'Black Wizard': 'Mago negro', 'Black Yeti': 'Yeti negro', 'Blade Gladiator': 'Gladiador de cuchillas',
    'Bleeding Sculpture': 'Escultura sangrante', 'Blow-Bug': 'Insecto explosivo', 'Blue Phoenix': 'Fénix azul', 'Boar': 'Jabalí',
    'Boar Axe Rider': 'Jinete de jabalí con hacha', 'Boat': 'Bote', 'Boomerang Orc': 'Orco con bumerán', 'Boulderthrower': 'Lanzarrocas',
    'Brutal Slasher': 'Tajador brutal', 'Brute Knight': 'Caballero bruto', 'Brute Swordsman': 'Espadachín bruto', 'Buddha': 'Buda',
    'Caesar Gladiator Minion': 'Esbirro del gladiador César', 'Camel': 'Camello', 'Camel Rider': 'Jinete de camello',
    'Camel Stables': 'Establo de camellos', 'Cat Statue': 'Estatua de gato', 'Cauldron': 'Caldero', 'Celestial Archer': 'Arquero celestial',
    'Celestial Cloud': 'Nube celestial', 'Celestial Garden': 'Jardín celestial', 'Celestial Lancer': 'Lancero celestial',
    'Celestial Priest': 'Sacerdote celestial', 'Celestial Reaper': 'Segador celestial', 'Celestial Shrine': 'Santuario celestial',
    'Centaur': 'Centauro', 'Centaur Gladiator': 'Gladiador centauro', 'Cerberus': 'Cerbero', 'Chained Chest': 'Cofre encadenado',
    'Chameleon': 'Camaleón', 'Chariot Gladiator': 'Gladiador en cuadriga', 'Chimera': 'Quimera', 'Cobra Rider': 'Jinete de cobra',
    'Coliseum': 'Coliseo', 'Colossal Cobra': 'Cobra colosal', 'Corrupted Ent': 'Ent corrupto', 'Corrupted Wizard': 'Mago corrupto',
    'Corrupted wizard': 'Mago corrupto', 'Crab Knight': 'Caballero cangrejo', 'Crab Stables': 'Establo de cangrejos',
    'Crimson Scale Boss': 'Jefe Escama Carmesí', 'Cyclops': 'Cíclope', 'Dark Abomination': 'Abominación oscura',
    'Dark Blow-Bug': 'Insecto explosivo oscuro', 'Dark Devourer': 'Devorador oscuro', 'Dark Evil God': 'Dios maligno oscuro',
    'Dark Evil God Minion': 'Esbirro del dios maligno', 'Dark Orks Banner': 'Estandarte de los orcos oscuros', 'Dark Spider': 'Araña oscura',
    'Deadly Dragon Boss': 'Jefe dragón mortal', 'Death Warrior': 'Guerrero de la muerte', 'Demolisher Gladiator': 'Gladiador demoledor',
    'Devil Gladiator': 'Gladiador demonio', 'Devourer': 'Devorador', 'Dolphin Fountain': 'Fuente del delfín', 'Draco Fountain': 'Fuente del dragón',
    'Dracula': 'Drácula', 'Draggy Boss': 'Jefe dragoncito', 'Dragon City': 'Ciudad dragón', 'Dragon Hunter': 'Cazador de dragones',
    'Dragon Killer Fortress': 'Fortaleza matadragones', "Druid's Hut": 'Cabaña del druida', "Druids' Council": 'Consejo de druidas', 'Drum': 'Tambor',
    'Drummer': 'Tamborilero', 'Dual Axe Orc': 'Orco de dos hachas', 'Earth Wizard': 'Mago de tierra', 'Egyptian Warrior': 'Guerrero egipcio',
    'Elemental Fire Colossus': 'Coloso elemental de fuego', 'Elemental Fire God': 'Dios elemental de fuego',
    'Elemental Forest Colossus': 'Coloso elemental del bosque', 'Elemental Forest God': 'Dios elemental del bosque',
    'Elemental Forest Minion': 'Esbirro elemental del bosque', 'Elemental Light Colossus': 'Coloso elemental de luz',
    'Elemental Light God': 'Dios elemental de luz', 'Elemental Light Goddess': 'Diosa elemental de luz', 'Elemental Fire Goddess': 'Diosa elemental de fuego',
    'Elemental Light Minion': 'Esbirro elemental de luz', 'Elemental Soul Colossus': 'Coloso elemental de almas',
    'Elemental Soul God': 'Dios elemental de almas', 'Elemental Soul Minion': 'Esbirro elemental de almas',
    'Elemental Water Colossus': 'Coloso elemental de agua', 'Elemental Water God': 'Dios elemental de agua',
    'Elemental Water Minion': 'Esbirro elemental de agua', 'Elf Archer': 'Arquero elfo', 'Elf Ballista': 'Balista élfica', 'Elf Druid': 'Druida elfo',
    'Elf Eagle Aviary': 'Aviario de águilas élfico', 'Elf Fountain': 'Fuente élfica', 'Elf Gazebo': 'Cenador élfico',
    'Elf Hero Statue': 'Estatua del héroe elfo', 'Elf Life Tree': 'Árbol de la vida élfico', 'Elf Royal Archer': 'Arquero real elfo',
    'Elf Tiger': 'Tigre élfico', 'Elf Warrior': 'Guerrero elfo', 'Elf Workshop': 'Taller élfico', 'Elven Crossbow': 'Ballestero elfo',
    'Ent Ancient Twister': 'Torbellino ent ancestral', 'Ent Spirit': 'Espíritu ent', 'Evil Anubis': 'Anubis maligno',
    'Evil Crows Whirlwind': 'Torbellino de cuervos', 'Evil Demon': 'Demonio maligno', 'Evil Mummy': 'Momia maligna',
    'Evil Pumpkin Monster': 'Monstruo calabaza maligno', 'Evil Scorpion': 'Escorpión maligno', 'Fire Soul Eater': 'Devorador de almas de fuego',
    'Fire T-Rex': 'T-Rex de fuego', 'Fire Tower': 'Torre de fuego', 'Forest': 'Bosque', 'Forest Bug': 'Insecto del bosque',
    'Furious Zeus': 'Zeus furioso', 'Genesis Earth Colossus': 'Coloso Génesis de tierra', 'Genesis Earth God': 'Dios Génesis de tierra',
    'Genesis Earth God Minion': 'Esbirro Génesis de tierra', 'Genesis Ice God': 'Dios Génesis de hielo',
    'Genesis Ice Minion': 'Esbirro Génesis de hielo', 'Genesis Iron Colossus': 'Coloso Génesis de hierro',
    'Genesis Ice Colossus': 'Coloso Génesis de hielo', 'Genesis Shadow Colossus': 'Coloso Génesis de sombra',
    'Genesis Iron God': 'Dios Génesis de hierro', 'Genesis Iron Minion': 'Esbirro Génesis de hierro', 'Genesis Shadow God': 'Dios Génesis de sombra',
    'Genesis Shadow Minion': 'Esbirro Génesis de sombra', 'Genesis Wind Colossus': 'Coloso Génesis de viento',
    'Genesis Wind God': 'Dios Génesis de viento', 'Genesis Wind Minion': 'Esbirro Génesis de viento', 'Ghost': 'Fantasma',
    'Giant Cyclops': 'Cíclope gigante', 'Giant Mamooth': 'Mamut gigante', 'Gladiator Bust Deco': 'Busto de gladiador',
    'Goat Sphynx': 'Esfinge de cabra', 'God Zeus': 'Dios Zeus', 'Golden Castle': 'Castillo dorado', 'Golden Dragon Boss': 'Jefe dragón dorado',
    'Golden Gladiator Statue': 'Estatua dorada de gladiador', 'Golden Golem': 'Gólem dorado', 'Golden Hall': 'Ayuntamiento dorado',
    'Golden Structure': 'Estructura dorada', 'Golden Tower': 'Torre dorada', 'Green Emerald': 'Esmeralda verde', 'Green Phoenix': 'Fénix verde',
    'Grim Reaper': 'La Parca', 'Grove': 'Arboleda', 'Gryphon Knight': 'Caballero grifo', 'Guardian Archer': 'Guardián arquero',
    'Guardian Axe': 'Guardián con hacha', 'Guardian Swordsman': 'Guardián espadachín', 'Halloween SuperTower': 'Súper torre de Halloween',
    'Happy Tree': 'Árbol feliz', 'Harpy': 'Arpía', 'Haunted House': 'Casa encantada', "Hell's Forge Island": 'Isla de la forja infernal',
    'Helmet Statue': 'Estatua de yelmo', 'Hercules': 'Hércules', 'Hercules Statue': 'Estatua de Hércules', 'Hermes Spearman': 'Lancero de Hermes',
    'Hermes Swordsman': 'Espadachín de Hermes', 'Hermit': 'Ermitaño', 'Hidros Titan': 'Titán Hidros', 'Horus Gryphon': 'Grifo de Horus',
    'Horus Herald': 'Heraldo de Horus', 'Huge Egg': 'Huevo enorme', 'Hurricane': 'Huracán', 'Ice Golem': 'Gólem de hielo',
    'Ice Tower': 'Torre de hielo', 'Iguazu Waterfalls': 'Cataratas del Iguazú', 'Impaler': 'Empalador', 'Imperial Elf Axe': 'Elfo imperial con hacha',
    'Imperial Elf Catapult': 'Catapulta élfica imperial', 'Imperial Elf Knight': 'Caballero elfo imperial', 'Inca God': 'Dios inca',
    'Infernal Archer': 'Arquero infernal', 'Infernal Halberdier': 'Alabardero infernal', 'Infernal Halberdiery': 'Cuartel de alabarderos infernales',
    'Infernal Kamikaze': 'Kamikaze infernal', 'Infernal Knight': 'Caballero infernal', 'Infernal Minion': 'Esbirro infernal',
    'Infernal Sculpture': 'Escultura infernal', 'Infernal Warrior': 'Guerrero infernal', 'Invisible Killer': 'Asesino invisible',
    'Isis Healer': 'Sanadora de Isis', 'Isis Statue': 'Estatua de Isis', 'Keops Pyramid': 'Pirámide de Keops', 'King Arthur': 'Rey Arturo',
    'Kite': 'Cometa', 'Knight Gladiator': 'Gladiador caballero', 'Krazy Kamikaze': 'Kamikaze loco', 'Level Up Statue': 'Estatua de nivel',
    'Leviathan': 'Leviatán', 'Library': 'Biblioteca', 'Lightning Tower': 'Torre del rayo', 'Limit Wizard': 'Mago del límite',
    'Lion Soul Gladiator': 'Gladiador alma de león', 'Little Spiky Spider': 'Arañita de púas', 'Luring Warrior': 'Guerrero señuelo',
    'Lythos Minion': 'Esbirro de Lythos', 'Mad Balrog': 'Balrog loco', 'Magma Fountain': 'Fuente de magma', 'Manticora': 'Mantícora',
    'Medieval Ether Messiah': 'Mesías del éter', 'Medieval Golden Slayer': 'Verdugo dorado medieval', 'Medieval Samurai': 'Samurái medieval',
    'Megahealing Angel': 'Ángel megasanador', 'Metal T-Rex': 'T-Rex metálico', 'Minotaur': 'Minotauro', 'Minotaur Gladiator': 'Gladiador minotauro',
    'Monster Hunter': 'Cazador de monstruos', 'Monster Mole': 'Topo monstruoso', 'Morocco Dealer': 'Mercader marroquí', 'Mr. Bones': 'Señor Huesos',
    'Mr. Troll': 'Señor Troll', 'Mrs. Troll': 'Señora Troll', 'Myth Statue': 'Estatua mítica', 'Necro  Abomination': 'Abominación necro',
    'Necro  Harvester': 'Segador necro', 'Necro  Multi-arms': 'Necro de muchos brazos', 'Necro Archer': 'Arquero necro',
    'Necro Doublesword': 'Necro de dos espadas', 'Necro Ghost': 'Fantasma necro', 'Necro Gryphon Knight': 'Caballero grifo necro',
    'Necro Horseman': 'Jinete necro', 'Necro King': 'Rey necro', 'Necro Paladin': 'Paladín necro', 'Necro Rhino': 'Rinoceronte necro',
    'Necro Shark Monster': 'Tiburón necro', 'Necro Warrior': 'Guerrero necro', 'Necro Winged Warrior': 'Guerrero alado necro',
    'Necro Worm': 'Gusano necro', 'Noodles': 'Fideos chinos', 'Orc Battering Ram': 'Ariete orco', 'Orc Spear Warrior': 'Orco lancero',
    'Parthenon': 'Partenón', 'Pharaoh': 'Faraón', 'Phoenix Blue Egg': 'Huevo de fénix azul', 'Phoenix Egg': 'Huevo de fénix', 'Poseidon': 'Poseidón',
    'Predator Lizard': 'Lagarto depredador', 'Priest Gladiator': 'Gladiador sacerdote', 'Priest Gladiator Pet': 'Mascota del gladiador sacerdote',
    'Priest Orc': 'Orco sacerdote', 'Pumpkin Monster': 'Monstruo calabaza', 'Pyros Titan': 'Titán Pyros', 'Queen Beast': 'Reina bestia',
    'Queen Beast Spawn': 'Cría de la reina bestia', 'Quetzacoatl': 'Quetzalcóatl', 'Ra Sphynx': 'Esfinge de Ra', 'Ra Statue': 'Estatua de Ra',
    'Red Samurai': 'Samurái rojo', 'Red Wizard': 'Mago rojo', 'Reptile Knight': 'Caballero reptil',
    'Reptile Knight Statue': 'Estatua del caballero reptil', 'Rhino Rider': 'Jinete de rinoceronte', 'Rhino Stables': 'Establo de rinocerontes',
    'Rockdriller': 'Perforarrocas', 'Rodas Colossus': 'Coloso de Rodas', 'Royal Archer Knight': 'Caballero arquero real',
    'Royal Archery': 'Arquería real', 'Royal Elf': 'Elfo real', 'Saint Basil Basilica': 'Catedral de San Basilio',
    'Sand Storm Whirlwind': 'Torbellino de arena', 'Sanddriller': 'Perforaarenas', 'Scarab': 'Escarabajo', 'Scarab Minion': 'Esbirro escarabajo',
    'Scarecrow': 'Espantapájaros', 'Seahorse': 'Caballito de mar', 'Seahorse Stables': 'Establo de caballitos de mar',
    'Silver Paladin': 'Paladín plateado', 'Skeleton Archer': 'Esqueleto arquero', 'Skull Statue': 'Estatua de calavera',
    'Skullz Big Amulet': 'Gran amuleto de calaveras', 'Slayer Minion': 'Esbirro verdugo', 'Snake Statue': 'Estatua de serpiente',
    'Snowy Kong': 'Kong de las nieves', 'Solar Structure': 'Estructura solar', 'Soul Eater': 'Devorador de almas',
    'Souls Whirlwind': 'Torbellino de almas', 'Spartan Champion': 'Campeón espartano', 'Spartan Swordsman': 'Espadachín espartano',
    'Sphinx': 'Esfinge', 'Sphynx': 'Esfinge egipcia', 'Spider Orc Rider': 'Orco jinete de araña', 'Spiky Spider': 'Araña de púas',
    'Sun Wizard': 'Mago del sol', 'Super Chameleon': 'Súper camaleón', 'Swamp Minion': 'Esbirro del pantano', 'Swamp Monster': 'Monstruo del pantano',
    'Sword Gladiator': 'Gladiador con espada', 'Sword Lion Warrior': 'Guerrero león', 'Sword Skeleton': 'Esqueleto con espada',
    'T-Rex Knight': 'Caballero T-Rex', 'TNT Orc': 'Orco dinamitero', 'The Phoenix': 'El Fénix', 'Tiny Fire God': 'Pequeño dios del fuego',
    'Tiny Water God': 'Pequeño dios del agua', 'Torch': 'Antorcha', 'Tornado Heaven': 'Tornado celestial', 'Trojan Horse': 'Caballo de Troya',
    'Voodoo Healer': 'Curandero vudú', 'Zombie': 'Zombi', 'Troll Archer': 'Arquero troll', 'Troll Cannon': 'Cañón troll', 'Troll Catapult': 'Catapulta troll', 'Troll Ram': 'Ariete troll',
    'Troll Scorpion': 'Escorpión troll', 'Turkish Archer': 'Arquero turco', 'Turkish Axeman': 'Hachero turco', 'Turkish Horseman': 'Jinete turco',
    'Turkish Swordsman': 'Espadachín turco', 'Tuthankamon': 'Tutankamón', 'Unicorn Statue': 'Estatua de unicornio',
    'Unleashed Balrog': 'Balrog desatado', 'Valkyr': 'Valquiria', 'Viking': 'Vikingo', 'Viking Axe Quarters': 'Cuartel de hacheros vikingos',
    'Viking Mistress': 'Dama vikinga', 'Viking Ship': 'Barco vikingo', 'Vulcano Golem': 'Gólem volcánico', 'Vulcano Minion': 'Esbirro volcánico',
    'Water Wizard': 'Mago del agua', 'Water well': 'Pozo de agua', 'Werewolf': 'Hombre lobo', 'Whirlpool': 'Remolino',
    'Whirlwind Minion': 'Esbirro torbellino', 'White Wizard': 'Mago blanco', 'Willy Wallace': 'William Wallace', 'Winged Knight': 'Caballero alado',
    'Winged Paladin': 'Paladín alado', 'Zeppelin': 'Zepelín', 'Pyramid': 'Pirámide', 'Garden': 'Jardín', 'Golden Fountain': 'Fuente dorada',
    'Guillotine': 'Guillotina', 'Prison': 'Prisión', 'Crocodile Pit': 'Foso de cocodrilos', 'Life Tree': 'Árbol de la vida',
    'Chinese Temple': 'Templo chino', 'Aztec Temple': 'Templo azteca', 'Atlantis Archery': 'Arquería de la Atlántida',
}

# Lo que sigue a «Dragón» o «Dragoncito» cuando el adulto no está en DRAGONS.
KINDS = {
    '2-Head Holydeath': 'bicéfalo sagrado', '3-Head Primal': 'primigenio de tres cabezas', 'Abyss Ancient': 'ancestral del abismo',
    'Ancient': 'ancestral', 'Black Demon Epic': 'épico demonio negro', 'Black Epic': 'épico negro', 'Blue Fire Djinn': 'genio de fuego azul',
    'Bones Cerberus': 'cerbero de huesos', 'Bull Armor': 'toro acorazado', 'Bull Extreme': 'toro extremo', 'Celestial': 'celestial',
    'Cerberus Ancient': 'cerbero ancestral', 'Core Ancient': 'ancestral del núcleo', 'Corpse Ancient': 'ancestral cadáver', 'Corrupted': 'corrupto', 'Dark Punky': 'punk oscuro',
    'Dark Shogun Epic': 'épico shogun oscuro', 'Devil Ancient': 'ancestral diablo', 'Diamonds Savage': 'salvaje de diamantes', 'Easter': 'de Pascua',
    'Electric Epic': 'épico eléctrico', 'Enel Epic': 'épico Enel', 'Ent Ancient': 'ancestral ent', 'Evil Orc': 'orco maligno',
    'Fire Cerberus': 'cerbero de fuego', 'Fire Extreme': 'extremo de fuego', 'Forest Extreme': 'extremo del bosque',
    'Frost Extreme': 'extremo helado', 'Frostfire': 'de hielo y fuego', 'Ghost Epic': 'épico fantasma', 'Golden Armor': 'de armadura dorada',
    'Golden Epic': 'épico dorado', 'Hellborn Ancient': 'ancestral infernal', 'Horned': 'cornudo', 'Horror Ancient': 'ancestral del horror',
    'Ivory Dinasty': 'de la dinastía de marfil', 'Jewel Epic': 'épico de joyas', 'Laser Epic': 'épico láser', 'Nebula Epic': 'épico nebulosa',
    'Neon Epic': 'épico de neón', 'Night Enel': 'Enel nocturno', 'Night Forge': 'de la forja nocturna', 'Orc': 'orco', 'Pharaoh': 'faraón',
    'Platinum Armor': 'de armadura de platino', 'Red Armor': 'de armadura roja', 'Red Djinn': 'genio rojo', 'Red-Hot Epic': 'épico al rojo vivo',
    'Rock Extreme': 'extremo de roca', 'Rock Savage': 'salvaje de roca', 'Rune Ancient': 'ancestral de runas', 'Saint George': 'de San Jorge',
    'Savage': 'salvaje', 'Scorch Savage': 'salvaje abrasador', 'Shaman Ancient': 'ancestral chamán', 'Shock Savage': 'salvaje eléctrico',
    'Shogun Epic': 'épico shogun', 'Skull Epic': 'épico calavera', 'Soul Extreme': 'extremo de almas', 'Space Savage': 'salvaje espacial',
    'Spawn Savage': 'salvaje engendro', 'Spectrum': 'espectro', 'Taiji Epic': 'épico taichí', 'Thunder Epic': 'épico del trueno',
    'Thunder Forge': 'de la forja del trueno', 'Venom Cerberus': 'cerbero venenoso', 'Wind Extreme': 'extremo del viento',
    'Wolf Ancient': 'ancestral lobo', 'Wraith Extreme': 'extremo espectral', 'Vulcano': 'volcánico',
}
PEOPLE = {
    'Aztec': ('azteca', 'azteca'), 'Viking': ('vikingo', 'vikinga'), 'Egyptian': ('egipcio', 'egipcia'), 'Chinese': ('chino', 'china'),
    'Elf': ('élfico', 'élfica'), 'Celestial': ('celestial', 'celestial'), 'Infernal': ('infernal', 'infernal'), 'Necro': ('necro', 'necro'),
    'Mythological': ('mitológico', 'mitológica'), 'Atlantis': ('de la Atlántida',) * 2, 'Halloween': ('de Halloween',) * 2, 'Gladiator': ('de gladiadores',) * 2,
    'Dark Orc': ('de los orcos oscuros',) * 2, 'Imperial Elf': ('de los elfos imperiales',) * 2, 'Pharaohs': ('del faraón',) * 2,
}
PLACES = {
    'House': ('Casa', 1), 'Tower': ('Torre', 1), 'Wall': ('Muralla', 1), 'Statue': ('Estatua', 1), 'Mine': ('Mina', 1), 'Archery': ('Arquería', 1), 'Farm': ('Granja', 1),
    'Field': ('Campo', 0), 'Mill': ('Molino', 0), 'Quarters': ('Cuartel', 0), 'Stables': ('Establo', 0),
}


def spanish(name):
    if name in NAMES:
        return NAMES[name]
    name = ' '.join(name.split())
    rider = re.fullmatch(r'(.+?)(?: Dragon)? Rider', name)
    if rider:
        dragon = spanish(rider[1] + ' Dragon')
        if dragon != rider[1] + ' Dragon':
            return 'Jinete del ' + dragon[0].lower() + dragon[1:] if dragon.startswith('Dragón') else 'Jinete de ' + dragon
    beast = re.fullmatch(r'(.+?) (Dragon|Draggy|Draggie)', name)
    if name in DRAGONS:
        return DRAGONS[name]
    if beast:
        adult = DRAGONS.get(beast[1] + ' Dragon')
        young = beast[2] != 'Dragon'
        if adult:
            return adult.replace('Dragón', 'Dragoncito', 1) if adult.startswith('Dragón') else 'Dragoncito ' + adult
        if beast[1] in KINDS:
            return f"{'Dragoncito' if young else 'Dragón'} {KINDS[beast[1]]}"
    place = re.fullmatch(f"({'|'.join(PEOPLE)}) ({'|'.join(PLACES)})", name)
    if place:
        noun, feminine = PLACES[place[2]]
        return f'{noun} {PEOPLE[place[1]][feminine]}'
    level = re.fullmatch(r'(.+?) (I{1,3}|IV|V|VI|\d+)', name)
    if level and level[1] in NAMES:
        return f'{NAMES[level[1]]} {level[2]}'
    flag = re.fullmatch(r'(.+) Flag', name)
    if flag:
        return 'Bandera de ' + COUNTRIES.get(flag[1], flag[1])
    barracks = re.fullmatch(r'(?:Barracks? (.+)|(.+) Barracks?)', name)
    if barracks:
        return 'Cuartel: ' + spanish(barracks[1] or barracks[2])
    return name


# Personajes distintos que en el juego original se llamaban igual (español, inglés).
TWINS = {9510: ('Templo de Cuyo', 'Temple of Cuyo'), 9511: ('Templo de John Narváez', 'Temple of John Narváez'), 9512: ('Templo de Pedro Narváez', 'Temple of Pedro Narváez'),
         501: ('Aldeana I', 'Villager Woman I'), 520: ('Escorpión de asedio', 'Siege Scorpion'), 538: ('Gran gólem de piedra', 'Great Stone Golem'),
         559: ('Esqueleto vikingo', 'Viking Skeleton'), 601: ('Troll jinete de rinoceronte', 'Troll Rhino Rider'),
         687: ('Jinete de rinoceronte infernal', 'Infernal Rhino Rider'), 759: ('Valquiria alada', 'Winged Valkyrie'),
         2370: ('Dragón ancestral del horror oscuro', 'Dark Horror Ancient Dragon'), 2375: ('Jinete del dragón ancestral del horror oscuro', 'Dark Horror Ancient Dragon Rider')}


def item_name(item, language='es'):
    twin = TWINS.get(int(item['id']))
    if twin:
        return twin[language != 'es']
    if language != 'es':
        return item['name']
    name = spanish(item['name'])
    if name.startswith('Cuartel: ') and name[9:] in item['name']:  # Sigue en inglés: se dice por la unidad que entrena.
        unit = get_item_from_id(int(item.get('trains') or 0))
        if unit:
            return 'Cuartel: ' + spanish(unit['name'])
    return name
