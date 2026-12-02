"""
Listas de apellidos y nombres comunes en Chile, para ocultar nombres de personas en lo que se escribe
antes de enviarlo a Gemini (ver privacidad.py).

Todo está sin tildes y en minúsculas (la "ñ" cuenta como "n"). No es una lista completa: sirve para los
casos más comunes. Un apellido poco común puede pasar, y por eso los textos le piden a la persona que no
escriba su nombre. Se evitaron palabras que además significan otra cosa ("luna", "cruz", "plaza"...).
"""

APELLIDOS = frozenset("""
gonzalez munoz rojas diaz perez soto contreras silva martinez sepulveda morales rodriguez lopez araya fuentes
hernandez torres espinoza flores castillo valenzuela tapia reyes gutierrez castro pizarro alvarez vasquez fernandez
sanchez carrasco gomez cortes herrera nunez jara vergara rivera figueroa riquelme garcia miranda bravo vera molina
vega campos sandoval orellana cardenas olivares alarcon gallardo ortiz garrido salazar guzman henriquez saavedra
navarro aguilera parra romero aravena vargas caceres yanez leiva escobar ramirez pena ruiz medina maldonado cabrera
pinto poblete moreno godoy lagos ibarra bustos acuna zuniga rios pereira paredes quezada trujillo lara ojeda ramos
cifuentes rebolledo jimenez carvajal tello galvez sanhueza barria rivas bahamondes santander becerra urrutia lizama
pacheco venegas valdes valdivia villarroel vilches oyarzun abarca aguirre alfaro almonacid alvear andrade aranda
arancibia arias arriagada astudillo avendano ayala baeza barraza barros bascunan benitez bernal bizama bonilla burgos
bustamante calderon canales cardona carmona carrillo casanova castaneda catalan cerda cisternas concha cordova correa
cuevas delgado dominguez duran echeverria elgueta escalona escudero espinosa farias ferrada fierro frias fuenzalida
gaete gajardo galaz gallegos gamboa garay gatica geraldo gimenez guerra guerrero hidalgo huerta hurtado illanes
inostroza iturra jaque jofre juarez labra letelier linares llanos lobos lucero macias machuca mancilla manriquez
mardones marques mellado merino montecinos montero monsalve montoya mujica naranjo nieto novoa ocampo olave oliva
olmos ortega osorio otarola pardo pavez pedreros pezoa quiroz quintana quinteros reinoso retamal riffo rocha roldan
roman rosales rozas saez salinas salgado santibanez sarmiento segovia serrano solis sotomayor suarez tobar toledo
torrealba troncoso ulloa urbina uribe valdebenito vallejos varas vejar velasquez velazquez viera villagra villegas
zamora zapata zavala aburto aedo agurto aliaga altamirano ampuero andaur antilef apablaza araneda arellano armijo
arredondo arteaga astete avila ayancan balboa barahona bastias bazan belmar bernales bernier berrios bobadilla bolados
bravo briones brito bruna bugueno cabezas cadiz calfunao callejas camus candia cantillana carreno cartes cayul
cespedes chavez chandia chacon cid clavijo coloma coronado cornejo cossio crisostomo cubillos curin dinamarca donoso
duarte encina espejo espinoza fajardo faundez figueroa fonseca fredes freire gaona garrao gonzales grandon guajardo
guerrero guevara gumucio hermosilla hormazabal hueche huenchuman huichalaf ibacache jelves jerez lillo lizana loyola
maturana meneses mercado mondaca montenegro morgado moya narvaez neira nahuelpan nahuelquin ormeno oses pailahual
painemal palacios palominos pasten pellegrini perea pinilla placencia ponce quilodran quilapi quijada quinteros
quiroga ravanal rebolledo requena riveros robles rodriguez roa rueda salamanca sagredo schmidt segura seguel sobarzo
sobrino soza tagle tamayo tejeda tiznado tolosa troncoso ugarte undurraga urzua vallejo valladares vasconcelos
vicencio vilca villanueva yevenes zambrano zenteno zepeda zurita
""".split())

NOMBRES = frozenset("""
maria jose juan luis carlos jorge pedro manuel francisco miguel patricio ricardo cristian cristobal felipe sebastian
matias nicolas diego javier rodrigo claudio mauricio eduardo fernando andres alejandro ignacio gonzalo benjamin
joaquin vicente tomas martin bastian maximiliano lucas agustin gabriel daniel david marcelo hector hugo oscar victor
raul sergio roberto alberto marco mario pablo rafael ramon samuel esteban fabian ivan leonardo patricia carolina
camila valentina constanza javiera fernanda catalina francisca daniela paula paola claudia andrea carmen rosa ana
luisa margarita marcela monica natalia pamela jessica karen karla macarena antonia isidora sofia florencia josefa
trinidad maite emilia martina agustina amanda barbara beatriz cecilia cristina elena elizabeth gloria graciela ines
isabel jacqueline jimena lorena maribel mariela marisol miriam nancy noelia olga pilar romina silvia soledad susana
tamara veronica viviana ximena yasna yolanda alicia aurora berta blanca carla delia eliana eugenia ingrid irma juana
laura lidia lucia magdalena mariana mercedes nelly norma raquel rebeca rosario sandra sara sonia teresa ursula
vanessa victoria yessica pia mateo emiliano renato bruno lautaro dante thiago ian simon amaro benjamin dylan kevin
brayan byron jonathan jonatan christian cristofer anibal arturo aldo alexis armando bernardo boris camilo cesar
cristobal danilo dario edgardo elias emilio enrique ernesto eugenio fidel gaspar german guillermo gustavo heriberto
humberto isaac jaime jeremias julio leandro leopoldo lorenzo marcos mariano nelson nestor nibaldo octavio orlando
osvaldo pascual plinio reinaldo rene rolando ruben salvador santiago saul sandro segundo tito ulises valentin
wilson yerko zacarias
""".split())

# Palabras que anuncian el nombre de alguien ("mi hijo Benjamín", "la señora Rosa", "el doctor Pérez").
CONTEXTO_NOMBRE = frozenset("""
hijo hija hijos hijas esposo esposa marido mujer pareja polola pololo mama papa madre padre hermano hermana abuelo
abuela tio tia primo prima sobrino sobrina nieto nieta cunado cunada suegro suegra amigo amiga vecino vecina
senor senora sr sra srta don dona doctor doctora dr dra la el
""".split())

# Títulos: lo que va con mayúscula inmediatamente después es un nombre, aunque no esté en las listas.
TITULOS = frozenset("senor senora sr sra srta don dona doctor doctora dr dra".split())
