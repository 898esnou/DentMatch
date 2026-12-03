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

# --- Ampliación (dic-2026): más nombres y apellidos frecuentes en Chile, hombres y mujeres. ---------------------
# Los nombres de esta lista se ocultan solos, con o sin mayúscula ("benjamin", "Felipe"), salvo los de
# NOMBRES_AMBIGUOS, que además son palabras comunes y exigen una señal (ver privacidad.py).
_NOMBRES_EXTRA = """
abel adan adolfo adrian alan alexander alex alfonso alfredo alonso alvaro ambrosio anselmo anthony antonio aquiles
ariel arnaldo arnoldo aurelio axel baltazar bartolome basilio belisario benedicto bernabe braulio brian bryan
cayetano celso cipriano conrado constantino cornelio damian dagoberto dilan dionisio donaldo edmundo edison edwin
efrain eleazar eliseo emanuel erick erwin esequiel eusebio evaristo ezequiel fabio facundo federico felix fermin
florencio florentino francis franco fredy freddy gael gerardo geraldo gerson gilberto giovanni gregorio hans harold
helmut hernan hernando hilario hipolito honorio horacio ismael israel ivo jacob jacinto jairo jean jeison jeisson
jhon john jonas jordan josue joel juvenal kenneth kurt lenin leonel lisandro lucio luciano ludwig macario manfred
marcial marcelino mauro maximo mathias michael milton misael moises nahuel narciso natalio nicanor nilo noe norberto
olegario omar otto ovidio paulo paulino pio porfirio quintin raimundo ramiro reynaldo rigoberto robinson rodolfo
rogelio roger romulo ronald rosendo sabino santos selim servando severino silvano silvestre stefano steven teodoro
teofilo thomas tiago timoteo tobias tulio ubaldo valerio venancio vladimir waldo walter wladimir yeison yonathan
yordan zenon aaron jeremy luka oliver ricardo nicolas lukas bautista sergio ariel cristobal gerald emmanuel yerko
caupolican nelson elvis ronny marlon jhonny johnny bayron wilmer yeferson jefferson alan alain andy anderson
pepe nacho beto lucho nico seba mati javi gabo pame cami pancha paty naty fran cata dani vero mari kari pauli
abigail adela adelina adriana agnes aida alejandra alexandra amalia amelia anabel anahi anastasia angela angelica
angelina anita antonella antonieta araceli ariadna ariela astrid aurelia ayleen ailen aylin ayelen belen bernardita
bianca brenda brigida camelia candelaria carina carlota caroline casandra celia celinda clarisa clementina clotilde
colomba corina cornelia dafne dagmar damaris dania dayana deborah denisse diana dina dominga dora dorotea edith
edita eleonora elisa elsa elvira emelina erika ester estefania estela eva evelyn fabiola felicia filomena fiorella
francesca gabriela geraldine gisela gladys greta haydee helen helena herminia hilda irene isabela isolda ivette
jenifer jennifer joan josefina jovita judith julia juliana julieta karina katherine katiuska kathy kiara laila
leticia liliana lina liliam lissette livia loreto lucila luciana lupe magaly malena manuela marcia mabel margot
mariluz marion marlene marta martha matilde maura mayra melanie melissa michelle mirta mirella mireya mia micaela
naomi natacha nayareth nicole nidia noemi nora nuria odette olivia ofelia paulina pamela pascale priscila rafaela
regina renata rita roxana rosana rosita ruth sabina salome samanta sabrina selena serena shirley silvana simona
soraya stephanie tabita tania tatiana thais tiara valeria vanesa vania virginia vivian wendy yanet yanira yaritza
yesenia yohana yuliana zoila zulema amaya maia montserrat monserrat rayen emily sophia paulette pascuala millaray
ignacia fabiana ximenita yasmin yamila jocelyn jocelyne scarlett scarlet giselle gisselle arlette ariana abril
maria jose juana bernarda elba erna eloisa elcira edelmira ema emma enriqueta ernestina eufemia fresia gilda
graciela herminda hortensia idalia ilse iris? ivonne jessenia judit karol katia kimberly lesly leslie liza lizette
lucrecia luisa lusia mabel macarena magdalena mara marcela margarita mariana marianela maricel maritza marjorie
marlen marta meche melania mercedes micaela mirna nadia nancy natalia nelly nerea nicol nilda nury oriana paola
pamela patricia paz perla pia rebeca rocio romina rosa rosalia rosario ruby sandra sara sheila silvia sonia
susan susana tamara tatiana teresa tiffany ursula valentina vanessa veronica victoria viviana yadira yamileth yasna
yenny yessenia ymelda zaida
""".replace("?", "").split()

# Nombres que además son palabras comunes ("una explicación clara", "tomas pastillas", "el mar", "la paz"):
# solo se ocultan con mayúscula y una señal (junto a un apellido, tras "mi hijo", "la señora"...).
NOMBRES_AMBIGUOS = frozenset("""
rosa pilar soledad victoria trinidad mercedes blanca pia luz paz sol angel amparo consuelo dolores esperanza flor
gloria mar nieves rocio santiago salvador tomas marco aurora alba perla margarita azucena jazmin jasmin violeta
celeste estrella carmen cruz lourdes milagros socorro guadalupe cielo dulce abril domingo fidel leon justo benito
clemente pascual belen caridad concepcion encarnacion natividad asuncion mariposa clara marina paloma alma alondra
dalia iris bella pancha julio marzo
""".split())

NOMBRES = NOMBRES | frozenset(_NOMBRES_EXTRA)
# Nombres sin otro significado: se ocultan donde aparezcan, con o sin mayúscula.
NOMBRES_SEGUROS = NOMBRES - NOMBRES_AMBIGUOS

_APELLIDOS_EXTRA = """
curiqueo rohland krauss
acevedo acosta adasme aguayo ahumada alamos alegria alvarado anabalon angulo aracena araos arcos arenas arevalo
arrue avaria avello azocar baez bahamonde balladares barrientos barrera barrios basaure bello beltran benavides
benavente berroeta bertin blest bocaz borquez bruce bunster cabello camano campillay canas carcamo careaga carvallo
casas castellon cavieres cea celis cerpa chamorro cienfuegos cisterna colipi collao colomer conejeros corral
corvalan crespo cuadra cuellar cumsille davila delgadillo duenas elorza epul esparza estay etcheverry fernandes
ferreira figueredo fica fuentealba galdames garces gavilan gordillo grez hoyos huaiquil hueque inzunza jaramillo
lamas lazo lecaros lepe lira lorca luengo macaya madariaga madrid maffei maira manquel manzano marchant marinan
marin marambio maureira mayorga medel mejias melo mena mendez mendoza meza mieres morande morel mosqueira
nancupil navea neculman noriega nunez ocares olea olguin otero padilla paillalef paineo parada peralta pereda
portales prado prieto puga quevedo quinones quintero quispe rabanal rangel recabarren redondo ricci rivero robledo
rubio sabando saldias salas samaniego sanmartin santelices sarabia sierra solorza sosa suazo tabilo tenorio tirado
torrejon tudela urra urrea valencia varela vazquez vidal vigil villalobos villalon villar vivanco yanez zarate
zuniga zuleta alcayaga alfaro almendras alvear amaya anguita arratia astorga atenas ayarza bahamondes balbontin
banados barrientos bassaure bernal bizama bolivar bravo brevis bustamante cabrales cabrera calbucura calfuman
campusano cantero cares carrasco casanueva castro catrileo cayupi cayuqueo chaparro cheuquel chiguay choque
cofre colihuinca collio cona coñoman cordero cortez cuyul de-la-fuente donoso echeverria eyzaguirre fierro
flores fuentes gaete galleguillos garay gutierrez hualpa huenchulaf huerta hurtado ibanez jorquera lagos lillo
llancaleo loncon lopez lumaco manquilef marileo mellado melillan millalonco millape montalva montiel nahuelcoy
nahuelhual naupayante painecura pilquiman quidel quiroz raguileo ramirez reuque rain rupayan segovia
""".replace("de-la-fuente", "").split()
APELLIDOS = APELLIDOS | frozenset(_APELLIDOS_EXTRA)

# Palabras que anuncian el nombre de alguien ("mi hijo Benjamín", "la señora Rosa", "el doctor Pérez").
CONTEXTO_NOMBRE = frozenset("""
hijo hija hijos hijas esposo esposa marido mujer pareja polola pololo mama papa madre padre hermano hermana abuelo
abuela tio tia primo prima sobrino sobrina nieto nieta cunado cunada suegro suegra amigo amiga vecino vecina
senor senora sr sra srta don dona doctor doctora dr dra la el
""".split())

# Títulos: lo que va con mayúscula inmediatamente después es un nombre, aunque no esté en las listas.
TITULOS = frozenset("senor senora sr sra srta don dona doctor doctora dr dra".split())

# Palabras tras las cuales un apellido de la lista cuenta aunque vaya en minúscula ("me atiende perez").
ANTES_DE_APELLIDO = frozenset(
    "atiende atendio atendera atender atendiendo apellido apellida senor senora sr sra srta don dona doctor doctora dr dra "
    "alumno alumna profesor profesora profe tutor tutora".split()
)
