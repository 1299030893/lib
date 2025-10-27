from base import transfer_worker_minimum
from ftp import transfer_worker_ftp
from gateway import transfer_worker_gateway

from wa.util import lp, ep, db_factory, locked_cur

import json

class transfer_worker_ccm(transfer_worker_minimum):
    ## コンストラクタ.
    #  @param self オブジェクトポインタ.
    #  @param manager 生成元クラス.
    #  @param upload_setting 転送設定.
    #  @param transfer_setting 転送先設定.
    #  @param urllist 転送元ファイルURLリスト.
    #  @return なし
    def __init__(self, manager, upload_setting, transfer_setting, urllist):
        # 派生元を初期化する.
        transfer_worker_minimum.__init__(self, manager, upload_setting, transfer_setting, urllist)

        self.__manager = manager
        self.__revert_transfer_setting_after_run = False
        self.__db = db_factory()
        try:
            # 転送実行クラスを選定する.
            self.__worker = self.get_worker(manager)
        except Exception as e:
            ep(str(e))
            self.__worker = None

    ## 転送実行処理.
    #  @param self オブジェクトポインタ.
    #  @return なし
    def run(self):
        try:
            # コンストラクタで選定した転送実行クラスにより転送処理を実行する.
            self.__worker.run()
        finally:
            # 実行後後処理ありの場合(実質的にはTypeがCiのみ).
            if self.__revert_transfer_setting_after_run:
                # データベースの当該ジョブの状態を更新する.
                sql = "update transfer_jobs set transfer_setting_json = ? where id = ?"

                transfer_setting_json = json.dumps(self.transfer_setting)

                lp("reverting transfer setting to " + transfer_setting_json)

                # データベースをロックする.
                # XXX should not use self.manager.worker_job_id  it should be passed by arg.
                with locked_cur(self.__db) as cur:
                    # sqlに記述したSQLコマンドを実行する.
                    cur.execute(sql, (transfer_setting_json, self.__manager.worker_job_id))

            # データベースをクローズする.
            self.__db.close()

    ## 中止要求処理.
    #  @param self オブジェクトポインタ.
    #  @return なし
    def stop(self):
        # 処理クラスが生成済の場合.
        if self.__worker:
            # 処理クラスに中止要求を出す.
            self.__worker.stop()

    ## 転送処理クラス生成処理.
    #  @param self オブジェクトポインタ.
    #  @param manager 生成元クラス.
    #  @return 転送処理クラスポインタ
    def get_worker(self, manager):
        # transfer_settingからtypeを取得する.
        typ = self.transfer_setting["type"].lower()

        # typeがftpの場合.
        if typ == "ftp":
            self.upload_setting.update(self.transfer_setting["option"])

            # FTP転送処理クラスを生成し、呼び元に渡す.
            return transfer_worker_ftp(manager, self.upload_setting, self.upload_setting, self.urllist)
        # typeがciの場合.
        elif typ == "ci":
            # xxx: gateway
            # get server setting
            sql = "select upload_setting_json from upload_settings where id = 1;"
            gateway_upload_setting_json = self.__db.execute(sql).fetchall()[0][0]
            gateway_upload_setting = json.loads(gateway_upload_setting_json)
            # apply token to server setting
            gateway_upload_setting.update(self.transfer_setting["option"])
            # because gateway plugin may overwrite transfer setting, re-write it after run worker
            self.__revert_transfer_setting_after_run = True
            
            # HTTPS転送処理クラスを生成し、呼び元に渡す.
            return transfer_worker_gateway(manager, gateway_upload_setting, {}, self.urllist)
            
