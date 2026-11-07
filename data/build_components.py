import csv
T14="https://store.tmotor.com/product/mn4014-kv330-motor-navigator-type.html"
T12="https://store.tmotor.com/goods.php?id=345"
T50="https://store.tmotor.com/goods.php?id=1000"
motors=[
 # id, mass_g(incl cable), max_cont_current_A, max_power_W, recommended_props, status, source
 ("MN4014_KV330",171,25,750,"P15x5|P16x5.4|P17x5.8","real",T14),
 ("MN4014_KV400",171,30,900,"P15x5|P16x5.4|P17x5.8","real",T14),
 ("MN4012_KV340",155,22,660,"P15x5|P16x5.4","real",T12),
 ("MN4012_KV400",155,25,750,"P15x5","real",T12),
 ("MN5008_KV340",135,35,760,"P17x5.8|P18x6.1","real",T50),
 ("MN5008_KV400",132,35,800,"P15x5|P16x5.4|P17x5.8","real",T50),
]
with open("motors.csv","w",newline="") as f:
    w=csv.writer(f); w.writerow(["motor","mass_g","max_current_A_180s","max_power_W_180s","tested_props","status","source"]); w.writerows(motors)

props=[
 ("P15x5",15,5.0,21.0,6.0,"real","https://store.tmotor.com/goods.php?id=381"),
 ("P16x5.4",16,5.4,25.0,7.0,"real","https://store.tmotor.com/product/polish-carbon-fiber-16x5_4-prop.html"),
 ("P17x5.8",17,5.8,26.5,7.5,"real","https://store.tmotor.com/product/polish-carbon-fiber-17x5_8-prop.html"),
 ("P18x6.1",18,6.1,31.5,8.2,"real","https://www.ligpower.com/product/18x6-1-polish-carbon-fiber-propeller.html"),
]
with open("props.csv","w",newline="") as f:
    w=csv.writer(f); w.writerow(["prop","diameter_in","pitch_in","mass_g_each","thrust_limit_kg","status","source"]); w.writerows(props)

G="https://www.grepow.com/uav-battery/tattu-6s-lipo-drone-battery.html"
cell_g=66.5; liion2p_g=928; overhead=liion2p_g-12*cell_g
bats=[
 ("LiPo_6S_4500","LiPo",4500,22.2,99.9,650,"138x42.5x52","real","Tattu TAA45006S25X6","https://www.grepow.com/uav-battery/tattu-6s-lipo-drone-battery.html"),
 ("LiPo_6S_6000","LiPo",6000,22.2,133.2,885,"148x45x59","real","Tattu TAA60006S35X6","https://www.grepow.com/uav-battery/tattu-6s-lipo-drone-battery.html"),
 ("LiPo_6S_7000","LiPo",7000,22.2,155.4,870,"138x42x65","real","Tattu TAA70006S25X9","https://www.grepow.com/uav-battery/tattu-6s-lipo-drone-battery.html"),
 ("LiPo_6S_8000","LiPo",8000,22.2,177.6,1140,"172x66x48","real","Tattu TARBAS08K0625X","https://www.grepow.com/uav-battery/tattu-6s-lipo-drone-battery.html"),
 ("LiPo_6S_9000","LiPo",9000,22.2,199.8,1173,"208x73x37","real","Tattu TAA90006S25E5","https://www.grepow.com/uav-battery/tattu-6s-lipo-drone-battery.html"),
 ("LiPo_6S_10000","LiPo",10000,22.2,222.0,1360,"177x66x58","real","Tattu TAA100006S30AX","https://www.grepow.com/uav-battery/tattu-6s-lipo-drone-battery.html"),
 ("LiPo_6S_12000","LiPo",12000,22.2,266.4,1532,"192x72x54","real","Tattu TAA120006S30E","https://www.grepow.com/uav-battery/tattu-6s-lipo-drone-battery.html"),
 ("LiPo_6S_16000","LiPo",16000,22.2,355.2,1974,"190x76x65","real","Tattu TAA160006S30X","https://www.grepow.com/uav-battery/tattu-6s-lipo-drone-battery.html"),
 ("LiPo_6S_22000","LiPo",22000,22.2,488.4,2460,"206x91x61","real","Tattu TAA22000BS30X","https://www.grepow.com/uav-battery/tattu-6s-lipo-drone-battery.html"),
 ("LiPo_6S_28000","LiPo",28000,22.2,621.6,3413,"205x121x67","real","Tattu TAA28K6S25ASX","https://www.grepow.com/uav-battery/tattu-6s-lipo-drone-battery.html"),
 ("LiPo_6S_30000","LiPo",30000,22.2,666.0,3494,"216x125x61","real","Tattu TARBAS30K0625X","https://www.grepow.com/uav-battery/tattu-6s-lipo-drone-battery.html"),
 ("LiIon_6S2P_8400_P42A","Li-ion",8400,21.6,round(8.4*21.6,1),928,"160x78x48","real","SBB 6S2P Molicel P42A",
  "https://maxterdrone.com/en/batteries/2546-sbb-6s2p-8400mah-li-ion-fpv-battery-molicel-p42a-21700.html"),
 ("LiIon_6S3P_12600_P42A","Li-ion",12600,21.6,round(12.6*21.6,1),round(18*cell_g+overhead),"160x117x48","synthesized",
  f"18 cells x {cell_g} g + pack overhead {overhead:.0f} g (6S2P pack 928 g minus 12 cells); dims = 6S2P widened by 1.5x",
  "https://uavgarage.com/product/6s-2p-li-ion-battery-pack"),
]
with open("batteries.csv","w",newline="") as f:
    w=csv.writer(f); w.writerow(["battery","chemistry","capacity_mAh","nominal_V","energy_Wh","mass_g","dims_mm","status","note","source"]); w.writerows(bats)

# Non-propulsion items: industry parts where a public spec exists, explicit assumptions otherwise
other=[
 # item, category, mass_g, power_W, status, note, source
 ("frame","frame",689,0.0,"real","UnmannedRC X650 frame kit, 650 mm wheelbase (reference for scaling)","https://unmannedrc.com/products/unmannedrc-x650-quadcopter-frame-kit"),
 ("flight_controller","avionics",34.6,2.5,"real","Holybro Pixhawk 6C plastic case; power 2.5 W is an assumption","https://www.mybotshop.de/Holybro-Pixhawk-6C-plastic-Set_2"),
 ("gnss","avionics",32.0,1.0,"real","Holybro M9N GPS, <200 mA @ 5 V","https://www.mybotshop.de/Holybro-Pixhawk-6C-plastic-Set_2"),
 ("esc_x4","avionics",23.2,0.0,"real","4 x Holybro Tekko32 F4 45A (5.8 g each); losses covered by power factor","https://cdn.shopify.com/s/files/1/0604/5905/7341/files/Holybro_Tekko32_F4_45A_ESC_SPEC.pdf"),
 ("power_wiring","avionics",100.0,0.0,"assumption","power module, distribution, wiring, RC receiver, mounts",""),
 ("datalink","avionics",98.0,4.0,"real","CubePilot Herelink air unit (video + telemetry), avg <= 4 W","https://www.getfpv.com/cubepilot-herelink-hd-air-unit-v1-1.html"),
 ("eoir_gimbal","payload",197.0,6.5,"real","SIYI ZT6 EO/IR 3-axis pod with damper, 6.5 W average","https://www.worldronemarket.com/siyi-zt6-user-manual/"),
 ("relay_radio","payload",425.0,25.0,"real","Silvus StreamCaster SC4200EP MANET radio, 425 g; datasheet 5-48 W, 25 W mid-load is an assumption","https://silvustechnologies.com/sc4200ep-datasheet"),
 ("release_mech","payload",55.0,0.5,"real","servo payload release (single), 55 g; idle power assumed","https://www.flyingtech.co.uk/electronics/drone-remote-control-payload-release-mechanism"),
 ("cargo","payload",1000.0,0.0,"assumption","transport cargo (mission definition), released at target",""),
]
with open("other_masses.csv","w",newline="") as f:
    w=csv.writer(f); w.writerow(["item","category","mass_g","power_W","status","note","source"]); w.writerows(other)
print("overhead",overhead, "6S3P mass", round(18*cell_g+overhead))
