extends Node3D

enum Effect { ISKRE, VATRA, DIM }
const CAPACITY = 300 # koliko ima mjesta za cestice

# bitno da pratimo redoslijed iz enuma
const PRESETS = [
	{
		"name": "Iskre", "texture": preload("res://assets/iskrica.tga"),
		"rate": 20.0, # broj rodjenja u sekundi
		"life": Vector2(2.0, 3.0), # raspon min max
		"size": Vector2(0.15, 0.20), 
		"growth": 1.8,
		"start": Color(1, 1, 0.85), 
		# ovu boju ima samo iskra na 60% zivota
		"middle": Color(1, 0.55, 0.12), 
		"end": Color(0.72, 0.12, 0.02), 
		"bg": Color(0.02, 0.02, 0.04)
	},
	{
		"name": "Vatra", "texture": preload("res://assets/cestica.bmp"),
		"rate": 95.0, 
		"life": Vector2(0.5, 1.5),
		"size": Vector2(0.25, 0.40), 
		"growth": 2.1,
		"start": Color(1, 0.82, 0.35), 
		"end": Color(0.9, 0.13, 0.025),
		"bg": Color(0.02, 0.02, 0.04)
	},
	{
		"name": "Dim", "texture": preload("res://assets/smoke.bmp"),
		"rate": 26.0, # dim se rijedje stvara, ali dulje zivi
		"life": Vector2(3.0, 5.0),
		"size": Vector2(0.30, 0.40), 
		"growth": 3.0,
		"start": Color(0.48, 0.49, 0.52), 
		"end": Color(0.19, 0.21, 0.24),
		"bg": Color(0.02, 0.02, 0.04)
	}
]


# opis jedne cestice, pamti stanje
# visutal.position je polozaj i tu se cuva
class Particle:
	var visual: MeshInstance3D # deklarira varijablu (cvor za crtanje)
	var material: StandardMaterial3D # neovisne boje i alfe
	var velocity: Vector3 # 3 broja, pomak po jednoj osi u jednoj sekundi
	var age: float = 0.0
	var lifetime: float = 0.0
	var start_size: float
	
	# na pocetku je 0<0 netocno, nakon smrti isto mjesto je slobodno
	func is_alive() -> bool:
		return age < lifetime

	# rodjenje je ponovno postavljanje podataka u vec postojecem zapisu
	func reset(effect: int) -> void:
		var preset: Dictionary = PRESETS[effect]
		# ponistava se starost (vrijeme opet mjerimo od nula za ovu cesticu)
		age = 0.0
		# odabiru se vijek i velicina (samo pri rodjenju)
		lifetime = randf_range(preset["life"].x, preset["life"].y)
		start_size = randf_range(preset["size"].x, preset["size"].y)
		
		# biraju se polozaj i brzina (jednom)
		# iskra izlazi iz tocke, a vatra i dim iz pravokutnika u xz ravnini
		# npr. dim zivi dulje, sporije se dize i vise raste
		match effect:
			Effect.ISKRE:
				visual.position = Vector3(
					0, 
					-1.3, # malo nize od ishodista
					0
				)
				# predznak odredjuje smjer
				velocity = Vector3(
					randf_range(-0.45, 0.45),
					randf_range(0.65, 1.10), 
					randf_range(-0.12, 0.12)
				)
			Effect.VATRA:
				visual.position = Vector3(
					randf_range(-0.22, 0.22), 
					-1.6, 
					randf_range(-0.15, 0.15)
				)
				velocity = Vector3(
					randf_range(-0.45, 0.45),
					randf_range(1.05, 1.95), 
					randf_range(-0.2, 0.2)
				)
			Effect.DIM:
				visual.position = Vector3(
					randf_range(-0.18, 0.18), 
					-1.7, 
					randf_range(-0.2, 0.2)
				)
				velocity = Vector3(
					randf_range(-0.20, 0.32),
					randf_range(0.43, 0.75), 
					randf_range(-0.13, 0.13)
				)
			
		# najprije primjeni novi izgled da se ne vidi boja
		# prethodne cestice
		apply_appearance(effect)
		visual.show()


	# jedan poziv obradjuje jednu cesticu
	# na kraju zivota cvor se sakrije, 
	# sljedeci spawn moze iskoristiti taj zapis
	func update(delta: float, effect: int) -> void:
		# preskace neaktivne cestice, a zive pomice do kraja koraka/zivota
		# neaktivno mjesto ceka sljedeci poziv funkcije
		if not is_alive():
			return
			
		# u zadnjem koraku cestica se krece samo do isteka zivota
		# zato posljednji korak skracujemo na preostali dio zivotnog vijeka
		# delta je trajanje koraka u sekundama
		
		# ako je starost 2.48s, a vijek 2.50s, za korak od 0.10s smijemo
		# koristiti samo 0.02s -> next_age je manja od dvije vrijednosti
		var next_age: float = minf(age + delta, lifetime)
		# razlika nove i stare vrijednosti daje stvarno trajanje gibanja 
		# u ovom koraku (cestica se nakon toga sakrije)
		var actual_delta: float = next_age - age
		# nema akceleracije pa je brzina stalna
		visual.position += velocity * actual_delta
		age = next_age
		
		# nakon zadnjeg koraka sakrij cvor i preskoci racunanje izgleda
		if not is_alive():
			visual.hide()
			return
			
		apply_appearance(effect)


	# izgled ovisi o proteklom udjelu zivota
	func apply_appearance(effect: int) -> void:
		var preset: Dictionary = PRESETS[effect]
		
		# t je protekli udio zivota
		# clampf zadrzava izmedju 0 i 1
		var t: float = clampf(age / lifetime, 0.0, 1.0)
		
		# lerpf znaci da velicina raste linearno, a+(b-a)*t
		
		# svaki put polazi od start_size kako se rast ne bi mnozio
		# iz kadra u kadar
		var size: float = lerpf(start_size, start_size * preset["growth"], t)
		
		# skaliranje po x i y cuva oblik kvadrata
		visual.scale = Vector3(size, size, 1.0)
		
		# iskre prolaze kroz 3 boje, a vatra i dim imaju samo 
		# pocetnu i zavrsnu
		var start: Color = preset["start"]
		var end: Color = preset["end"]
		var color: Color
		
		if effect == Effect.ISKRE:
			var middle: Color = preset["middle"]
			if t < 0.6: # prvih 60% zivota ovdje cini cijeli prvi prijelaz
				color = start.lerp(middle, t / 0.6)
			else:
				# preostalih 40% preslikava se na 0 do 1
				color = middle.lerp(end, (t - 0.6) / 0.4) 
		else:
			# vatra i dim imaju samo jedan prijelaz
			color = start.lerp(end, t)
		
		# iskre i vatra blijede od rodjenja, a dim se postupno pojavljuje
		# alfa opada, iskra raste ali se sve slabije vidi
		color.a = 1.0 - t
		if effect == Effect.DIM:
			color.a *= minf(1.0, t * 5.0) * 0.65
		
		material.albedo_color = color


# podaci zajednicki cijelom sustavu
# svi zapisi koriste isti trenutacni efekt
var particles: Array[Particle] = []
var textures: Array[Texture2D] = []
var effect: int = Effect.ISKRE
# ako kadar traje 0.03s, onda trebamo stvoriti npr 50*0.03=1.5 iskri po kadru
# zato cemo stvorit 3 cijele, a 0.5 zapamtiti za iduci kadar
var emission_credit: float = 0.0
var emitting: bool = true # iskljucivanje emisije ne zaustavlja zive cestice
var camera: Camera3D
var angle: float = 0.0 # kut u radijanima za kruzenje oko osi y
var status: Label


# za svaku sliku pripremamo teksturu samo jednon, u funkciji _ready
# ovdje racunamo alfu piksela, a u apply_appearance alfu cijele cestice
func prepare_texture(index: int) -> Texture2D:
	var source: Texture2D = PRESETS[index]["texture"]
	var image: Image = source.get_image()
	if image.is_compressed() and image.decompress() != OK:
		push_error("Ne mogu dekomprimirati teksturu za efekt " 
		+ PRESETS[index]["name"])
		return source
	image.convert(Image.FORMAT_RGBA8)
	image.clear_mipmaps() # stare umanjene slike nece odgovarat
	# izmjenjenim pikselima
	var width: int = image.get_width()
	var height: int = image.get_height()
	
	# od indeksa piksela dobivamo udaljenost od sredista
	# radius opisuje gdje se piksel nalazi unutar teksture!
	for y in range(height):
		for x in range(width):
			var c: Color = image.get_pixel(x, y)
			var bright: float = maxf(c.r, maxf(c.g, c.b))
			var uv := Vector2(float(x) / (width - 1), float(y) / (height - 1))
			var radius: float = uv.distance_to(Vector2(0.5, 0.5))
			
			# rub postupno postaje proziran za meksi prijelaz
			var mask: float = 1.0 - smoothstep(0.12, 0.48, radius)
			
			match index:
				Effect.ISKRE:
					# ne mijenjano rgb, slika vec ima svoju alfu
					c.a *= mask
				Effect.VATRA:
					# koristi svjetlinu, dijeli s najvecom vr u RGB
					var d: float = maxf(bright, 0.000001)
					c = Color(c.r / d, c.g / d, c.b / d, bright)
				Effect.DIM:
					# RGB postaje bijel pa materijal odredjuje nijansu dima
					c = Color(1, 1, 1, clampf(bright / 0.37, 0.0, 1.0) * mask)
			
			image.set_pixel(x, y, c)
	
	image.generate_mipmaps() # obnovi umanjene slike iz obradjenih piksela
	
	return ImageTexture.create_from_image(image)


# jednom stvaramo 300 zapisa i njihove graficke cvorove
# izvodi se kad je scena spremna (stvaramo objekte koji ostaju u memoriji)
func _ready() -> void:
	for index in range(PRESETS.size()):
		textures.append(prepare_texture(index))

	camera = Camera3D.new()
	# stavlja kameru u stablo scene
	add_child(camera)
	camera.fov = 60.0
	camera.make_current()
	camera.environment = Environment.new()
	camera.environment.background_mode = Environment.BG_COLOR
	update_camera()
	
	# QuadMesh je geometrija ravnog cetverokuta (nju dijele svi primjerci)
	var shared_mesh := QuadMesh.new()
	shared_mesh.size = Vector2.ONE
	
	# predlozak materijala iz kojeg nastaju kopije
	var template := StandardMaterial3D.new()
	# SHADING_MODE_UNSHADED daje boju neovisnu o svjetlima u sceni
	template.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	# alfa 0 znaci skroz prozirno, 1 znaci neprozirno
	template.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	# postavka materijala za okretanje prema kameri
	template.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	# cuva se zadano skaliranje pa se vidi idalje rast cestice
	template.billboard_keep_scale = true
	# crtaju se obe strane
	template.cull_mode = BaseMaterial3D.CULL_DISABLED
	# bez upisa dubine u spremnik, ali uz test dubine
	template.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	

	# svi dijele geometriju, ali svaka cestica mijenja svoju boju i alfu
	# izvrsava se 300 puta
	for i in range(CAPACITY):
		var p := Particle.new()
		# cvor u sceni, ima svoj polozaj, mjerilo i vidljivost
		p.visual = MeshInstance3D.new()
		p.visual.mesh = shared_mesh
		p.material = template.duplicate(false) as StandardMaterial3D
		p.visual.material_override = p.material
		add_child(p.visual)
		# spremamo zapis u polje da mu svaka iduca petlja moze pristupit
		particles.append(p)
	
	# tekst se crta u zasebnom sloju
	var layer := CanvasLayer.new()
	add_child(layer)
	status = Label.new()
	layer.add_child(status)
	status.position = Vector2(20, 16)
	status.add_theme_font_size_override("font_size", 18)
	status.add_theme_color_override("font_outline_color", Color.BLACK)
	status.add_theme_constant_override("outline_size", 5)
	select_effect(Effect.ISKRE) # pocetni efekt
	

# pri odabiru efekta gasi stare cestice, ponistava ostale
# ukljucuje emisiju, bira pozadinu, teksturu i nacin mijesanja
func select_effect(index: int) -> void:
	effect = index
	emission_credit = 0.0
	emitting = true
	camera.environment.background_color = PRESETS[effect]["bg"]
	for p in particles:
		# sve cestice dobivaju age=lifetime, cvor se skriva i dobit
		# ce novu strukturu, tako nijedna stara iskra nece nastaviti
		# put prikazana kao npr oblak dima
		p.age = p.lifetime 
		p.visual.hide()
		p.material.albedo_texture = textures[effect]
		if effect == Effect.DIM:
			# MIX mijesa boju s pozadinom prema alfi
			# u apply_appearance alfa dim raste do prve petine zivota, 
			# a onda ce blijediti
			p.material.blend_mode = BaseMaterial3D.BLEND_MODE_MIX
		else:
			# ADD mode zbraja doprinose preklopljenih cestica
			p.material.blend_mode = BaseMaterial3D.BLEND_MODE_ADD


func update_camera() -> void:
	# postavlja kameru na kruznicu polumjera 5.5 u ravnini xz
	camera.position = Vector3(sin(angle) * 5.5, 0, cos(angle) * 5.5)
	# usmjeravanje kamere prema ishodistu
	camera.look_at(Vector3.ZERO, Vector3.UP)


# godot poziva jednom po kadru
# u svakom kadru prvo azuriramo postojece cestice i oslobadjamo mjesta
func _process(delta: float) -> void:
	# pomicanje kamere 
	if Input.is_physical_key_pressed(KEY_LEFT):
		angle -= delta
	if Input.is_physical_key_pressed(KEY_RIGHT):
		angle += delta
	
	update_camera()
	
	# u svakom prolazu oznacava jednu cesticu i obradi se samo ona
	# prvo se azuriraju postojece, a istekle odmah oslobadjaju mjesta
	for p in particles:
		p.update(delta, effect)
		
	# broj rodjenja po sek mozemo pretvoriti u broj rodjenja po kadru
	# tek kada znamo trajanje tog kadra -> koristimo deltu 
	# za gibanje ali i za emisiju

	# stvaramo samo cijele cestice, razlomljeni dio prenosimo u iduci kadar
	var preset: Dictionary = PRESETS[effect]
	if emitting: 
		emission_credit += preset["rate"] * delta
		var count: int = int(emission_credit)
		emission_credit -= count
		spawn(count)
	
	# brojimo nakon rodjenja kako bi brojac ukljucio i najnovije cestice
	var active: int = 0
	for p in particles:
		if p.is_alive():
			active += 1
			
	status.text = "Žive čestice  %d / %d" % [active, CAPACITY]
	status.text += "
		\n1 Iskre   2 Vatra   3 Dim    
		
		Razmak  emisija    
		R  reset    
		← →  kamera
	"


# rodjenje (petlja trazi slobodno mjesto za upis novih podataka)
# visak se ne prenosi
func spawn(count: int) -> void:
	for p in particles:
		# prekidamo petlju kad ih je dovoljno rodjeno
		if count == 0:
			break
		# je li starost manja od vijeka? mjesto je slobodno ako nije
		if not p.is_alive():
			p.reset(effect)
			count -= 1


# reagira na dogadjaj (tipka)
func _input(event: InputEvent) -> void:
	var key := event as InputEventKey
	if key == null or not key.pressed or key.echo:
		return
	match key.keycode:
		KEY_1:
			select_effect(Effect.ISKRE)
		KEY_2:
			select_effect(Effect.VATRA)
		KEY_3:
			select_effect(Effect.DIM)
		KEY_R:
			select_effect(effect)
		KEY_SPACE:
			emitting = not emitting # mijenja emisiju, zive cestice nastavljaju
